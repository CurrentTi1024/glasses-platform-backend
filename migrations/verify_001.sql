-- Verify only in an empty, isolated development database after 001_init.sql.
-- All synthetic data is rolled back. Never run against company production data.
BEGIN;
DO $$
DECLARE n integer;
BEGIN
  SELECT count(*) INTO n FROM information_schema.tables WHERE table_schema='glasses' AND table_type='BASE TABLE';
  IF n <> 8 THEN RAISE EXCEPTION 'expected 8 business tables, got %',n; END IF;
  INSERT INTO glasses.apps(app_id,app_name,entry_url,min_bridge_version,created_by,updated_by)
  VALUES('verify-app','Verify','https://apps.example.com/verify','1.0.0','test-admin','test-admin');
  BEGIN
    UPDATE glasses.apps SET status='PUBLISHED' WHERE app_id='verify-app';
    RAISE EXCEPTION 'published without icon accepted';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    INSERT INTO glasses.apps(app_id,app_name,entry_url,min_bridge_version,created_by,updated_by)
    VALUES('verify-app','Duplicate','https://apps.example.com/verify','1.0.0','test-admin','test-admin');
    RAISE EXCEPTION 'duplicate appId accepted';
  EXCEPTION WHEN unique_violation THEN NULL; END;
  UPDATE glasses.apps SET icon_object_key='glasses/apps/verify-app/icons/1234567890abcdef1234567890abcdef.png',revision=2 WHERE app_id='verify-app' AND revision=1;
  GET DIAGNOSTICS n=ROW_COUNT;IF n<>1 THEN RAISE EXCEPTION 'CAS expected 1 row'; END IF;
  UPDATE glasses.apps SET app_name='stale' WHERE app_id='verify-app' AND revision=1;
  GET DIAGNOSTICS n=ROW_COUNT;IF n<>0 THEN RAISE EXCEPTION 'stale CAS accepted'; END IF;
  INSERT INTO glasses.app_access_rules(app_id,principal_type,principal_id,created_by) VALUES('verify-app','DEPARTMENT','test-dept','test-admin');
  BEGIN
    INSERT INTO glasses.app_access_rules(app_id,principal_type,principal_id,created_by) VALUES('verify-app','ALL','not-star','test-admin');
    RAISE EXCEPTION 'invalid ALL accepted';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    INSERT INTO glasses.app_access_rules(app_id,principal_type,principal_id,created_by) VALUES('verify-app','DEPARTMENT','test-dept','test-admin');
    RAISE EXCEPTION 'duplicate grant accepted';
  EXCEPTION WHEN unique_violation THEN NULL; END;
  INSERT INTO glasses.user_apps(user_id,app_id) VALUES('test-user','verify-app');
  BEGIN
    DELETE FROM glasses.apps WHERE app_id='verify-app';
    RAISE EXCEPTION 'delete referenced app accepted';
  EXCEPTION WHEN foreign_key_violation THEN NULL; END;
  INSERT INTO glasses.devices(device_id,serial_number,created_by,updated_by) VALUES('00000000-0000-4000-8000-000000000001','TEST-SN','test-admin','test-admin');
  BEGIN
    INSERT INTO glasses.devices(device_id,serial_number,created_by,updated_by) VALUES('00000000-0000-4000-8000-000000000002','TEST-SN','test-admin','test-admin');
    RAISE EXCEPTION 'duplicate SN accepted';
  EXCEPTION WHEN unique_violation THEN NULL; END;
  BEGIN
    UPDATE glasses.devices SET battery_pct=101 WHERE serial_number='TEST-SN';
    RAISE EXCEPTION 'bad battery accepted';
  EXCEPTION WHEN check_violation THEN NULL; END;
  INSERT INTO glasses.device_bindings(device_id,user_id,bound_by) VALUES('00000000-0000-4000-8000-000000000001','test-user','test-admin');
  BEGIN
    INSERT INTO glasses.device_bindings(device_id,user_id,bound_by) VALUES('00000000-0000-4000-8000-000000000001','other-user','test-admin');
    RAISE EXCEPTION 'duplicate binding accepted';
  EXCEPTION WHEN unique_violation THEN NULL; END;
  INSERT INTO glasses.app_version_policies(platform,min_app_version,latest_app_version,updated_by) VALUES('IOS','1.2.0','1.10.0','test-admin');
  BEGIN
    UPDATE glasses.app_version_policies SET min_app_version='1.10.0',latest_app_version='1.2.0' WHERE platform='IOS';
    RAISE EXCEPTION 'numeric version order not enforced';
  EXCEPTION WHEN check_violation THEN NULL; END;
  INSERT INTO glasses.operation_logs(actor_id,action,target_type,target_id,result,request_id,details)
  VALUES('test-admin','CREATE','APP','verify-app','SUCCESS','verify-1','{"revision":1}'::jsonb);
  BEGIN
    INSERT INTO glasses.operation_logs(actor_id,action,target_type,target_id,result,request_id,details)
    VALUES('test-admin','CREATE','APP','verify-app','SUCCESS','verify-2',to_jsonb(repeat('x',9000)));
    RAISE EXCEPTION 'invalid audit details accepted';
  EXCEPTION WHEN check_violation THEN NULL; END;
  INSERT INTO glasses.common_configs(config_group,config_key,display_name,config_value,updated_by)
  VALUES('display','product_name','Product name','"Test Glasses"'::jsonb,'test-admin');
  BEGIN
    INSERT INTO glasses.common_configs(config_group,config_key,display_name,config_value,updated_by)
    VALUES('display','product_name','Duplicate','"Other"'::jsonb,'test-admin');
    RAISE EXCEPTION 'duplicate common config accepted';
  EXCEPTION WHEN unique_violation THEN NULL; END;
  RAISE NOTICE 'PASS: 8 tables, NOT NULL/unique/FK/status/icon, CAS, department rules, serial/binding, numeric version, audit JSON and config constraints.';
END $$;
ROLLBACK;
