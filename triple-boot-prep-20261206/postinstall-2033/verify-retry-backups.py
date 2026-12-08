from pathlib import Path
from datetime import datetime
from compression import zstd
import hashlib,json,time

root=Path(__file__).resolve().parent
cfg=json.loads((root/'migration-config.json').read_text('utf-8'))
started=time.monotonic()
records=[]
expected={
    'installed-ubuntu-before-migration':(r'\\.\PhysicalDrive1',941429358592,82778783744,cfg['SOURCE_RAW_SHA256']),
    'reserved-150GiB-before-migration':(r'\\.\PhysicalDrive1',755774070784,161061273600,None),
    'shared-esp-before-migration':(r'\\.\PhysicalDrive0',20480,4089446400,None),
    'new-ubuntu-esp-before-migration':(r'\\.\PhysicalDrive1',940302139392,1127219200,None),
    'F-before-space-restoration':(r'\\.\PhysicalDrive1',916835344384,23466082304,None),
}
for name in ['backup-verification.json','extra-backup-verification.json']:
    proof=json.loads((root/'migration-backup'/name).read_text('utf-8'))
    assert proof['allBackupsReadbackVerified']
    if name=='backup-verification.json': assert proof['physicalDiskGuid']==cfg['HYV_DISK_GUID']
    for row in proof['records']:
        assert row['name'] in expected and row['name'] not in [r['name'] for r in records]
        source,offset,size,raw_sha=expected[row['name']]
        assert (row['sourceDevice'],row['sourceOffset'],row['sourceBytes'])==(source,offset,size)
        if 'physicalDiskGUID' in row:
            expected_disk=cfg['YMTC_DISK_GUID'] if row['name']=='shared-esp-before-migration' else cfg['HYV_DISK_GUID']
            assert row['physicalDiskGUID']==expected_disk
        if raw_sha is not None: assert row['rawSHA256']==raw_sha
        path=Path(row['path'])
        before=path.stat()
        assert before.st_size==row['archiveBytes'] and row['decompressedReadbackVerified']
        with path.open('rb') as stream:
            archive_sha=hashlib.file_digest(stream,'sha256').hexdigest()
        raw=hashlib.sha256();total=0
        with zstd.ZstdFile(path,'rb') as stream:
            while block:=stream.read(16*1024*1024):
                total+=len(block);raw.update(block)
                assert total<=row['sourceBytes']
        after=path.stat()
        assert (before.st_size,before.st_mtime_ns)==(after.st_size,after.st_mtime_ns)
        assert total==row['sourceBytes'] and raw.hexdigest()==row['rawSHA256']
        item=dict(row,archiveSHA256=archive_sha,reverifiedAt=datetime.now().astimezone().isoformat(),archiveMtimeNs=after.st_mtime_ns)
        records.append(item)
        print(json.dumps({'name':row['name'],'reverified':True,'archiveSHA256':archive_sha,'elapsedSeconds':round(time.monotonic()-started,1)}),flush=True)
assert {row['name'] for row in records}==set(expected)
result={'completedAt':datetime.now().astimezone().isoformat(),'allBackupsReadbackVerified':True,'allCompressedArchivesRehashed':True,'records':records,'elapsedSeconds':round(time.monotonic()-started,1)}
output=root/'retry-backup-content-verification.json'
assert not output.exists(),'Preserve the existing retry verification report'
output.write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps({'allFiveBackupsReverified':True,'elapsedSeconds':result['elapsedSeconds']}),flush=True)
