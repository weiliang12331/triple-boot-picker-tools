from pathlib import Path
from datetime import datetime
from compression import zstd
import struct,uuid,hashlib,json,shutil
OUT=Path(__file__).resolve().parent/'migration-backup'
items=[
 ('shared-esp-before-migration',r'\\.\PhysicalDrive0','76cc1c41-b6e8-4d22-8dc2-7672c4a1bef9',20480,4089446400),
 ('new-ubuntu-esp-before-migration',r'\\.\PhysicalDrive1','075b9fae-1072-4916-ac78-a7bc3d57e005',940302139392,1127219200),
 ('F-before-space-restoration',r'\\.\PhysicalDrive1','075b9fae-1072-4916-ac78-a7bc3d57e005',916835344384,23466082304)]
records=[]
for name,device,guid,offset,size in items:
    dest=OUT/(name+'.img.zst');assert not dest.exists(),dest
    with open(device,'rb',buffering=0) as source:
        source.seek(512);h=source.read(512)
        assert h[:8]==b'EFI PART' and str(uuid.UUID(bytes_le=h[56:72]))==guid
        if device.endswith('0'):
            source.seek(0);(OUT/'YMTC-primary-gpt.bin').write_bytes(source.read(34*512))
            source.seek(1024209543168-33*512);(OUT/'YMTC-backup-gpt.bin').write_bytes(source.read(33*512))
        source.seek(offset);digest=hashlib.sha256();done=0
        with zstd.ZstdFile(dest,'wb',level=1) as writer:
            while done<size:
                blob=source.read(min(16*1024*1024,size-done));assert blob
                digest.update(blob);writer.write(blob);done+=len(blob)
                assert shutil.disk_usage(OUT).free>12*1024**3
        expected=digest.hexdigest()
    digest=hashlib.sha256();done=0
    with zstd.ZstdFile(dest,'rb') as source:
        while blob:=source.read(16*1024*1024):digest.update(blob);done+=len(blob)
    assert done==size and digest.hexdigest()==expected
    row={'name':name,'sourceDevice':device,'physicalDiskGUID':guid,'sourceOffset':offset,'sourceBytes':size,'archiveBytes':dest.stat().st_size,'path':str(dest),'rawSHA256':expected,'decompressedReadbackVerified':True,'sourceReadOnly':True}
    records.append(row);(OUT/(name+'-verification.json')).write_text(json.dumps(row,indent=2),encoding='utf-8')
    print(json.dumps(row),flush=True)
(OUT/'extra-backup-verification.json').write_text(json.dumps({'completedAt':datetime.now().astimezone().isoformat(),'allBackupsReadbackVerified':True,'records':records},indent=2),encoding='utf-8')
