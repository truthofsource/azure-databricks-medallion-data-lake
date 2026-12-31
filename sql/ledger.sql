-- Apply once to an empty, dedicated Azure SQL database.
CREATE SCHEMA intake;
GO
CREATE TABLE intake.files (
 alias char(1) COLLATE Latin1_General_100_BIN2 PRIMARY KEY CHECK(alias IN ('A','B','C','D')),
 source_id varchar(255) COLLATE Latin1_General_100_BIN2 UNIQUE NOT NULL,
 revision varchar(128) COLLATE Latin1_General_100_BIN2 NOT NULL,
 digest char(64) NOT NULL,
 etag varchar(128) COLLATE Latin1_General_100_BIN2 NULL,
 verdict varchar(10) NULL,
 scanned_at datetime2 NULL,
 decision varchar(10) NULL,
 reviewed_by nvarchar(128) NULL,
 reviewed_at datetime2 NULL,
 reason nvarchar(255) NULL
);
CREATE TABLE intake.batch (
 singleton int PRIMARY KEY CHECK(singleton=1),
 ocr varchar(12) NOT NULL DEFAULT 'new',
 receipt varchar(128) NULL,
 export_digest char(64) NULL,
 export_etag varchar(128) NULL
);
INSERT intake.batch(singleton) VALUES (1);
GO
CREATE PROCEDURE intake.pin @k char(1), @id varchar(255), @rev varchar(128), @digest char(64)
AS
BEGIN
 SET NOCOUNT ON;
 IF NOT EXISTS (SELECT 1 FROM intake.files WHERE alias=@k)
  INSERT intake.files(alias,source_id,revision,digest) VALUES (@k,@id,@rev,@digest);
 IF NOT EXISTS (SELECT 1 FROM intake.files WHERE alias=@k AND source_id=@id AND revision=@rev AND digest=@digest)
  THROW 51000,'Source changed',1;
END;
GO
CREATE PROCEDURE intake.bind_blob @k char(1), @etag varchar(128)
AS
BEGIN
 SET NOCOUNT ON;
 UPDATE intake.files SET etag=@etag WHERE alias=@k AND (etag IS NULL OR etag=@etag);
 IF @@ROWCOUNT<>1 THROW 51001,'Version mismatch',1;
END;
GO
CREATE PROCEDURE intake.scan @k char(1), @etag varchar(128), @result varchar(10)
AS
BEGIN
 SET NOCOUNT ON;
 IF @result IS NULL OR @result NOT IN ('clean','blocked') THROW 51002,'Invalid result',1;
 UPDATE intake.files SET verdict=CASE WHEN verdict='blocked' THEN 'blocked' ELSE @result END,
 scanned_at=SYSUTCDATETIME() WHERE alias=@k AND etag=@etag;
 IF @@ROWCOUNT<>1 THROW 51003,'Unbound or stale event',1;
END;
GO
CREATE PROCEDURE intake.review @k char(1), @etag varchar(128), @digest char(64),
 @decision varchar(10), @reason nvarchar(255)
AS
BEGIN
 SET NOCOUNT ON;
 UPDATE intake.files SET decision=@decision,reason=@reason,reviewed_by=USER_NAME(),
 reviewed_at=SYSUTCDATETIME() WHERE alias=@k AND etag=@etag AND digest=@digest
 AND verdict='clean' AND decision IS NULL AND LEN(TRIM(@reason))>0
 AND ((@k='D' AND @decision='hold') OR (@k IN ('A','B','C') AND @decision='approve'));
 IF @@ROWCOUNT<>1 THROW 51004,'Review rejected',1;
END;
GO
CREATE VIEW intake.status AS
 SELECT alias,digest,etag,verdict,decision FROM intake.files;
GO
CREATE VIEW intake.progress AS
 SELECT ocr,receipt,export_digest,export_etag FROM intake.batch;
GO
CREATE PROCEDURE intake.advance @action varchar(12), @value varchar(128)=NULL, @etag varchar(128)=NULL
AS
BEGIN
 SET NOCOUNT ON;
 SET XACT_ABORT ON;
 BEGIN TRANSACTION;
 IF (SELECT COUNT(*) FROM intake.files WITH (UPDLOCK,HOLDLOCK)
   WHERE verdict='clean' AND etag IS NOT NULL AND
   decision=CASE WHEN alias='D' THEN 'hold' ELSE 'approve' END)<>4
  THROW 51005,'Review incomplete or blocked',1;
 UPDATE intake.batch SET
   ocr=CASE @action WHEN 'reserve' THEN 'reserved' WHEN 'record' THEN 'submitted' ELSE 'verified' END,
   receipt=CASE WHEN @action='record' THEN @value ELSE receipt END,
   export_digest=CASE WHEN @action='ready' THEN @value ELSE export_digest END,
   export_etag=CASE WHEN @action='ready' THEN @etag ELSE export_etag END
 WHERE singleton=1 AND (
  (@action='reserve' AND ocr='new') OR
  (@action='record' AND ocr='reserved' AND LEN(@value)>0) OR
  (@action='finish' AND ocr='submitted' AND receipt=@value) OR
  (@action='ready' AND ocr='verified' AND LEN(@value)=64 AND @etag IS NOT NULL
   AND (export_digest IS NULL OR (export_digest=@value AND export_etag=@etag))));
 IF @@ROWCOUNT<>1 THROW 51006,'Transition rejected',1;
 COMMIT;
END;
GO
CREATE ROLE lake_worker;
CREATE ROLE lake_scanner;
CREATE ROLE lake_reviewer;
GRANT SELECT ON intake.status TO lake_worker, lake_reviewer;
GRANT SELECT ON intake.progress TO lake_worker;
GRANT EXECUTE ON intake.pin TO lake_worker;
GRANT EXECUTE ON intake.bind_blob TO lake_worker;
GRANT EXECUTE ON intake.advance TO lake_worker;
GRANT EXECUTE ON intake.scan TO lake_scanner;
GRANT EXECUTE ON intake.review TO lake_reviewer;
