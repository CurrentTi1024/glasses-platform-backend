"""Private S3 objects: immutable PNGs, short signed URLs, no request-path deletion."""
import io
import uuid
import anyio
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError,BotoCoreError
from PIL import Image,UnidentifiedImageError,ImageOps
from app.modules.policy import invalid_icon,no_icon,unavailable_icon

class IconStore:
    def __init__(self,settings):
        self.settings=settings
        config=Config(connect_timeout=5,read_timeout=10,retries={"mode":"standard","max_attempts":1},
            s3={"addressing_style":"path","signature_version":"s3v4"},
            signature_version="s3v4",request_checksum_calculation="when_required",
            response_checksum_validation="when_required")
        common=dict(aws_access_key_id=settings.minio_access_key,aws_secret_access_key=settings.minio_secret_key,
                    region_name=settings.minio_region,config=config)
        self.client=boto3.client("s3",endpoint_url=settings.minio_endpoint,**common)
        self.signer=boto3.client("s3",endpoint_url=settings.minio_public_endpoint,**common)
        self.limiter=anyio.CapacityLimiter(settings.object_concurrency)

    async def ready(self):
        await anyio.to_thread.run_sync(lambda:self.client.head_bucket(Bucket=self.settings.minio_bucket),limiter=self.limiter)

    def url(self,row,fixture):
        key=row["icon_object_key"]
        if not key:return fixture["DefaultIconUrl"]
        return self.signer.generate_presigned_url("get_object",Params={"Bucket":self.settings.minio_bucket,"Key":key},ExpiresIn=self.settings.signed_url_seconds)

    def _encode(self,raw):
        if not raw or len(raw)>self.settings.max_icon_bytes:raise invalid_icon()
        try:
            with Image.open(io.BytesIO(raw)) as im:
                if im.format not in ("PNG","JPEG","WEBP") or not 1<=im.width<=1024 or not 1<=im.height<=1024 or getattr(im,"n_frames",1)>1:
                    raise invalid_icon()
                im.verify()
            with Image.open(io.BytesIO(raw)) as im:
                im.load()
                normalized=ImageOps.exif_transpose(im)
                image=normalized.convert("RGBA" if "A" in normalized.getbands() or "transparency" in normalized.info else "RGB")
                # Do not carry over EXIF, ICC, textual metadata.
                clean=Image.new(image.mode,image.size)
                clean.paste(image)
                buf=io.BytesIO();clean.save(buf,format="PNG")
                result=buf.getvalue()
                if len(result)>self.settings.max_icon_bytes:raise invalid_icon()
                return result
        except (UnidentifiedImageError,Image.DecompressionBombError,OSError,ValueError,SyntaxError):
            raise invalid_icon() from None

    async def upload(self,id,raw):
        png=await anyio.to_thread.run_sync(lambda:self._encode(raw),limiter=self.limiter)
        key=f"glasses/apps/{id}/icons/{uuid.uuid4().hex}.png"
        try:
            await anyio.to_thread.run_sync(lambda:self.client.put_object(
                Bucket=self.settings.minio_bucket,Key=key,Body=png,ContentType="image/png"),limiter=self.limiter)
        except (BotoCoreError,ClientError):raise unavailable_icon() from None
        return key

    async def verify(self,key):
        try:
            info=await anyio.to_thread.run_sync(lambda:self.client.head_object(Bucket=self.settings.minio_bucket,Key=key),limiter=self.limiter)
        except ClientError as exc:
            if exc.response.get("ResponseMetadata",{}).get("HTTPStatusCode")==404:raise no_icon() from None
            raise unavailable_icon() from None
        except BotoCoreError:raise unavailable_icon() from None
        if info.get("ContentLength",0)<=0 or info.get("ContentType")!="image/png":raise no_icon()

    async def close(self):
        await anyio.to_thread.run_sync(self.client.close,limiter=self.limiter)
        await anyio.to_thread.run_sync(self.signer.close,limiter=self.limiter)
