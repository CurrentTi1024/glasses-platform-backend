"""One async engine per service process; PostgreSQL is authoritative."""
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from app.modules.policy import conflict, duplicate, missing, MAX_REV

PROJECTION = """
SELECT a.*, EXISTS(SELECT 1 FROM glasses.app_access_rules g WHERE g.app_id=a.app_id) AS has_approved_audience,
       EXISTS(SELECT 1 FROM glasses.app_access_rules g WHERE g.app_id=a.app_id AND
          ((g.principal_type='ALL' AND g.principal_id='*') OR
           (g.principal_type='USER' AND g.principal_id=:user_id) OR
           (g.principal_type='DEPARTMENT' AND g.principal_id=:dept_id AND :dept_id <> ''))) AS granted,
       EXISTS(SELECT 1 FROM glasses.user_apps u WHERE u.app_id=a.app_id AND u.user_id=:user_id) AS joined
FROM glasses.apps a
"""
def principal(fixture):
    return dict(user_id=fixture["NativeUserId"],dept_id=fixture["NativeDepartmentId"])

class Registry:
    def __init__(self,settings):
        self.engine=create_async_engine(settings.database_url,pool_size=settings.pool_size,
            max_overflow=settings.max_overflow,pool_timeout=settings.pool_timeout,
            pool_pre_ping=True,connect_args={"command_timeout":settings.db_command_timeout,"timeout":settings.pool_timeout})

    async def ready(self):
        async with self.engine.connect() as conn:
            num=(await conn.execute(text("""SELECT count(*) FROM information_schema.tables WHERE table_schema='glasses'
              AND table_name IN ('apps','app_access_rules','user_apps','devices','device_bindings',
              'app_version_policies','operation_logs','common_configs')"""))).scalar_one()
            if num!=8:raise RuntimeError("Apply explicit PostgreSQL migrations before starting the service.")
            exists=(await conn.execute(text("SELECT to_regclass('public.alembic_version') IS NOT NULL"))).scalar_one()
            if not exists:raise RuntimeError("Expected Alembic revision 001 is not installed.")
            heads=(await conn.execute(text("SELECT version_num FROM public.alembic_version"))).scalars().all()
            if heads!=["001"]:raise RuntimeError("Expected Alembic revision 001 is not installed.")

    async def close(self):await self.engine.dispose()

    async def find_in(self,conn,id,fixture):
        row=(await conn.execute(text(PROJECTION+" WHERE a.app_id=:id"),principal(fixture)|{"id":id})).mappings().first()
        return dict(row) if row else None

    async def find(self,id,fixture):
        async with self.engine.connect() as conn:return await self.find_in(conn,id,fixture)

    async def list(self,fixture):
        async with self.engine.connect() as conn:
            result=await conn.execute(text(PROJECTION+' ORDER BY a.app_id COLLATE "C"'),principal(fixture))
            return [dict(row) for row in result.mappings()]

    async def admin_page(self,fixture,keyword,status,page,size):
        filters=""" WHERE (CAST(:all_scope AS boolean) OR a.app_id=ANY(CAST(:scope AS text[])))
              AND (CAST(:status AS text) IS NULL OR a.status=:status)
              AND (strpos(lower(a.app_id), lower(:keyword))>0 OR strpos(lower(a.app_name), lower(:keyword))>0)"""
        scope=fixture["AdminManageAppIds"]
        params=principal(fixture)|dict(all_scope="*" in scope,scope=scope,status=status,
                                     keyword=keyword,limit=size,offset=(page-1)*size)
        async with self.engine.connect() as conn:
            # Count and page are from one consistent snapshot, including empty high pages.
            async with conn.begin():
                await conn.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
                total=(await conn.execute(text("SELECT count(*) FROM glasses.apps a"+filters),params)).scalar_one()
                result=await conn.execute(text(PROJECTION+filters+' ORDER BY a.app_id COLLATE "C" LIMIT :limit OFFSET :offset'),params)
                return [dict(row) for row in result.mappings()],total

    async def version_policy(self):
        async with self.engine.connect() as conn:
            result=(await conn.execute(text("SELECT min_app_version,latest_app_version FROM glasses.app_version_policies WHERE platform='IOS'"))).mappings().first()
            return dict(result) if result else None

    async def audit(self,conn,id,fixture,action,request_id,revision):
        await conn.execute(text("""INSERT INTO glasses.operation_logs(actor_id,action,target_type,target_id,result,request_id,details)
        VALUES (:actor,:action,'APP',:id,'SUCCESS',:request_id,jsonb_build_object('revision',CAST(:revision AS bigint)))"""),
          dict(actor=fixture["AdminUserId"],action=action,id=id,request_id=request_id,revision=revision))

    async def create(self,row,fixture,request_id):
        async with self.engine.begin() as conn:
            result=await conn.execute(text("""INSERT INTO glasses.apps
                (app_id,app_name,entry_url,min_bridge_version,required_capabilities,created_by,updated_by)
                VALUES (:app_id,:app_name,:entry_url,:min_bridge_version,CAST(:required_capabilities AS text[]),:actor,:actor)
                ON CONFLICT (app_id) DO NOTHING RETURNING app_id"""),row|{"actor":fixture["AdminUserId"]})
            if result.first() is None:raise duplicate()
            output=await self.find_in(conn,row["app_id"],fixture)
            await self.audit(conn,row["app_id"],fixture,"CREATE_APP",request_id,1)
            return output

    async def change(self,id,expected,fixture,request_id,action,change):
        # Row lock plus revision CAS; no external IO inside the transaction.
        async with self.engine.begin() as conn:
            exists=(await conn.execute(text("SELECT app_id FROM glasses.apps WHERE app_id=:id FOR UPDATE"),{"id":id})).first()
            if exists is None:raise missing()
            current=await self.find_in(conn,id,fixture)
            if current["revision"]!=expected:raise conflict()
            changed=change(current)
            if changed is None:return current
            revision=expected+1
            if revision>MAX_REV:raise RuntimeError("Revision exhausted.")
            params=changed|dict(id=id,expected=expected,revision=revision,actor=fixture["AdminUserId"])
            result=await conn.execute(text("""UPDATE glasses.apps SET app_name=:app_name,
                icon_object_key=:icon_object_key,entry_url=:entry_url,min_bridge_version=:min_bridge_version,
                required_capabilities=CAST(:required_capabilities AS text[]),status=:status,
                revision=:revision,updated_by=:actor,updated_at=now()
                WHERE app_id=:id AND revision=:expected RETURNING app_id"""),params)
            if result.first() is None:raise conflict()
            await self.audit(conn,id,fixture,action,request_id,revision)
            return await self.find_in(conn,id,fixture)
