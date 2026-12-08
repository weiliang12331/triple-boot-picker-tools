from pathlib import Path
from datetime import datetime
import json,hashlib,struct,uuid,shutil,os
from compression import zstd
OUT=Path(__file__).resolve().parent/'migration-backup'
OUT.mkdir(exist_ok=True)
DEVICE=r'\\.\PhysicalDrive1'
DISKSIZE=1024209543168
EXPECTED_GUID='075b9fae-1072-4916-ac78-a7bc3d57e005'

def read_at(f,off,n):
    assert off%512==0 and n%512==0
    f.seek(off);blob=f.read(n);assert len(blob)==n;return blob

with open(DEVICE,'rb',buffering=0) as source:
    header=read_at(source,512,512)
    assert header[:8]==b'EFI PART' and str(uuid.UUID(bytes_le=header[56:72]))==EXPECTED_GUID
    entries=read_at(source,struct.unpack_from('<Q',header,72)[0]*512,16384)
    wanted={
      'd3029082-0e07-4125-ad27-d8df9e35579a':(755774070784,161061273600),
      '0e434dc7-3e3b-4a52-a0dc-821f598845d5':(941429358592,82778783744),
      '7530eae6-07ad-4ce8-b1fe-0777655de02e':(940302139392,1127219200),
      '59d3fb47-6585-4c14-832f-b47c708c1170':(916835344384,23466082304)}
    for pos in range(0,len(entries),128):
        item=entries[pos:pos+128]
        if not any(item[:16]):continue
        uid=str(uuid.UUID(bytes_le=item[16:32]));first,last=struct.unpack_from('<QQ',item,32)
        if uid in wanted:assert (first*512,(last-first+1)*512)==wanted.pop(uid),(uid,first,last)
    assert not wanted,wanted
    for name,off,n in [('primary-gpt',0,34*512),('backup-gpt',DISKSIZE-33*512,33*512)]:
        dst=OUT/(name+'.bin');assert not dst.exists();dst.write_bytes(read_at(source,off,n))
    ext=read_at(source,941429358592+1024,1024)
    assert struct.unpack_from('<H',ext,56)[0]==0xef53
    assert str(uuid.UUID(bytes=ext[104:120]))=='7528f323-eba3-47d3-8a8d-69a8bbfb5cb6'
    target=read_at(source,755774070784,512)
    assert target[3:11]==b'NTFS    '
    records=[]
    for name,offset,size in [('installed-ubuntu-before-migration',941429358592,82778783744),('reserved-150GiB-before-migration',755774070784,161061273600)]:
        archive=OUT/(name+'.img.zst')
        assert not archive.exists(),archive
        digest=hashlib.sha256();done=0;last=0
        source.seek(offset)
        with zstd.ZstdFile(archive,'wb',level=1) as writer:
            while done<size:
                block=source.read(min(16*1024*1024,size-done))
                assert block,'Short raw read'
                digest.update(block);writer.write(block);done+=len(block)
                if done-last>=8*1024**3 or done==size:
                    assert shutil.disk_usage(OUT).free>12*1024**3,'Insufficient backup headroom'
                    print(f'{name}: backup {done}/{size}',flush=True);last=done
        expected=digest.hexdigest();recovered=hashlib.sha256();total=0
        with zstd.ZstdFile(archive,'rb') as reader:
            while block:=reader.read(16*1024*1024):recovered.update(block);total+=len(block)
        assert total==size and recovered.hexdigest()==expected,'Backup readback mismatch'
        row={'name':name,'path':str(archive),'sourceDevice':DEVICE,'sourceOffset':offset,'sourceBytes':size,'archiveBytes':archive.stat().st_size,'rawSHA256':expected,'decompressedReadbackVerified':True,'sourceReadOnly':True}
        records.append(row)
        (OUT/(name+'-verification.json')).write_text(json.dumps(row,indent=2),encoding='utf-8')
        print(json.dumps(row),flush=True)
report={'completedAt':datetime.now().astimezone().isoformat(),'physicalDiskGuid':EXPECTED_GUID,'sourceReadOnly':True,'allBackupsReadbackVerified':True,'records':records}
(OUT/'backup-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
