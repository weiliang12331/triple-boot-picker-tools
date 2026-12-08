"""Bounded round-3 evidence from previously discovered named files.
No recursive filesystem discovery, mounts, raw APFS access, installation or firmware changes.
Only new audit-round3 JSON is written. Archive members are listed, never extracted/executed.
"""
from pathlib import Path
import datetime, hashlib, json, plistlib, struct, tarfile, zipfile
OUT = Path(__file__).resolve().parent
PREV = OUT.parent / 'agent-efi'
BACKUP = Path(r'D:\Administrator\Desktop\2026-12-5黑苹果备份')
HANDOFF = Path(r'D:\Hackintosh-Handoff-20261129')
HISTORY = Path(r'D:\Administrator\MyDocuments\ChatGPT\黑苹果')

def readj(p): return json.loads(Path(p).read_text('utf-8-sig'))
def digest(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda:f.read(8*1024*1024),b''): h.update(chunk)
    return h.hexdigest()
def fileinfo(p):
    p=Path(p); s=p.stat()
    return {'path':str(p),'bytes':s.st_size,'sha256':digest(p),'modified':datetime.datetime.fromtimestamp(s.st_mtime).astimezone().isoformat()}
def normtext(p): return Path(p).read_text('utf-8-sig').replace('\r\n','\n').strip()
def emit(name, value):
    p=OUT/name
    assert not p.exists(), 'Preserve prior evidence: '+str(p)
    p.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')

oldhw=readj(PREV/'hardware-current.json'); newhw=readj(OUT/'hardware-current-round3.json')
oldparts=readj(PREV/'partitions-current.json'); newparts=readj(OUT/'partitions-current-round3.json')
oldmon=readj(PREV/'monitor-current.json'); newmon=readj(OUT/'monitor-current-round3.json')
newmon_norm=[{'Name':x['FriendlyName'],'Status':x['Status'],'InstanceId':x['InstanceId'],'Parent':next((p['Data'] for p in x['Properties'] if p['KeyName']=='DEVPKEY_Device_Parent'),None)} for x in newmon]
oldpci=[x for x in oldhw['Network'] if x['PNPDeviceID'].startswith('PCI\\')]
newpci=[x for x in newhw['Network'] if x['PNPDeviceID'].startswith('PCI\\')]
sortparts=lambda xs: sorted(xs,key=lambda x:(x['DiskNumber'],x['PartitionNumber']))
apfs=next(p for p in newparts if p['GptType'].lower()=='{7c3457ef-0000-11aa-aa11-00306543ecac}')
hist_apfs=readj(HISTORY/'APFS-只读卷核查.json')
hist_gpu=readj(HANDOFF/'证据/GPU历史技术摘要.json')
hist_recent=readj(HISTORY/'WiFi只读检查-20261129-2012/无线与最近启动-只读.json')
inventory={
 'time':datetime.datetime.now().astimezone().isoformat(),
 'previous_vs_current':{
  'processor_identical':oldhw['Processor']==newhw['Processor'][0],
  'graphics_identical':oldhw['Graphics']==newhw['Graphics'],
  'physical_pci_network_identical':oldpci==newpci,
  'secure_boot_identical':oldhw['UEFISecureBoot']==newhw['UEFISecureBoot'],
  'partitions_full_records_identical':sortparts(oldparts)==sortparts(newparts),
  'monitor_records_identical':oldmon==newmon_norm,
  'firmware_listing_normalized_identical':normtext(PREV/'firmware-current.txt')==normtext(OUT/'firmware-current-round3.txt'),
  'key_hashes':newhw['KeyFiles']
 },
 'current_APFS_partition':apfs,
 'historical_APFS_mapping':{'historical_record_path':str(HISTORY/'APFS-只读卷核查.json'),'historical_partition_number':hist_apfs['Partition'],'current_partition_number':apfs['PartitionNumber'],'offset_matches':hist_apfs['PartitionOffset']==apfs['Offset'],'size_matches':hist_apfs['PartitionSize']==apfs['Size'],'historical_container_uuid':hist_apfs['ContainerUuid'],'current_container_uuid_remeasured':False,'warning':'Match by same disk, APFS GPT type, byte offset and size; partition numbering is not a persistent identity. No raw APFS data read in round3.'},
 'historical_macos':{'source':str(HISTORY/'WiFi只读检查-20261129-2012/无线与最近启动-只读.json'),'collected':hist_recent['CollectedAt'],'version':hist_recent['SystemVersion'],'build':hist_recent['SystemBuild'],'container_xid':hist_recent['ContainerXid'],'latest_bootguard_line':hist_recent['LatestBootguardLines'][-1],'bootguard_modified_utc':hist_recent['BootguardModified'],'registered_network_interface':hist_recent['NetworkInterfaces']['Interfaces'],'not_live':True},
 'limits':['This Windows snapshot cannot certify live macOS GPU/Metal/network or BIOS Above4G/CSM/ReBAR settings','Historical APFS parser claims and selected technical fragments are retained evidence, not fresh APFS seal or whole-volume verification']
}
assert all(v for k,v in inventory['previous_vs_current'].items() if k.endswith('identical'))
assert inventory['historical_APFS_mapping']['offset_matches'] and inventory['historical_APFS_mapping']['size_matches']
emit('inventory-round3-comparison.json',inventory)

media=[]
for root in [Path('H:/com.apple.recovery.boot'),BACKUP/'com.apple.recovery.boot']:
    dmg=root/'BaseSystem.dmg'; chunk=root/'BaseSystem.chunklist'
    di=fileinfo(dmg); ci=fileinfo(chunk)
    ch=chunk.read_bytes(); header=struct.unpack_from('<4sIBBBBQQQ',ch)
    with dmg.open('rb') as f:
        f.seek(-512,2); footer=f.read(512)
        assert footer[:4]==b'koly'
        xo,xl=struct.unpack_from('>QQ',footer,216)
        assert xl < 16*1024*1024 and xo+xl <= dmg.stat().st_size
        f.seek(xo); metadata=plistlib.loads(f.read(xl))
    di.update({'classification':'BaseSystem recovery environment; not a complete offline macOS installer','udif_footer':'koly','udif_xml_bytes':xl,'udif_partition_names':[x.get('Name') for x in metadata.get('resource-fork',{}).get('blkx',[])],'recorded_before_sha_matches':di['sha256']=='c9fff24b410ae134c6be17ebd4194e0ad3d73bb839a65f8d94c93a20fe97cd1e','apple_origin_independently_authenticated':False})
    ci.update({'CNKL_magic':header[0].decode('ascii'),'chunk_count':header[6],'apple_signature_checked':False,'chunk_checksums_rerun':False,'note':'Previous round verified 85 SHA256 chunks. Round3 hashes DMG again and reads header; does not repeat full chunk validation or authenticate Apple signature.'})
    media.extend([di,ci])

for relative, expected, classification in [
 ('nullmoth-nvidia-3.1.tar.gz','e59b3183c53c9946fd123613bb06536a4a5c587120cb5383e62db6f1f672e4a1','NullMoth community GPU driver package, not macOS installation media'),
 ('NVIDIA-Linux-x86_64-620.70.06.run','29118e3abd08c07559bcca3d9c76238d039490af0362a2e5bcfcbe7204afd4b1','NVIDIA Linux self-extracting driver/firmware source; not macOS installation media; never executed'),
 ('HeliPort.dmg','49cbe7abea742a3c662a836f14c05b79b3e6e6577c897b57101f5bd0a086eec8','HeliPort Wi-Fi companion app disk image, not macOS installation media')]:
    row=fileinfo(HANDOFF/relative);row.update({'classification':classification,'matches_local_historical_source_record_hash':row['sha256']==expected,'historical_expected_sha256':expected,'fresh_publisher_authentication':False});media.append(row)
    assert row['matches_local_historical_source_record_hash']
with tarfile.open(HANDOFF/'nullmoth-nvidia-3.1.tar.gz','r:gz') as t:
    members=t.getmembers()
    tarinfo={'path':str(HANDOFF/'nullmoth-nvidia-3.1.tar.gz'),'member_count':len(members),'all_under_pkgroot':all(m.name.startswith('pkgroot') for m in members),'macOS_installer_payload_names':[m.name for m in members if any(x in m.name.lower() for x in ['installassistant.pkg','sharedsupport.dmg','installesd.dmg'])],'first_20_names':[m.name for m in members[:20]],'extracted_or_executed':False}

roots=readj(OUT/'media-roots-current.json')
mediareport={
 'time':datetime.datetime.now().astimezone().isoformat(),
 'search_scope':[x['Root'] for x in roots],
 'E_mac_exists':roots[0]['Exists'],'E_mac_immediate_entry_count':len(roots[0]['Entries']),
 'discovery_method':'glob tool for all files, media/image/archive suffixes and Install filenames; read-only Get-ChildItem -Force only for three root directory inventories. No whole-machine or raw APFS content scan.',
 'glob_patterns':['**/*','**/*.{dmg,iso,img,pkg,ipsw,chunklist,raw,vhdx,vmdk}','**/*.{zip,7z,rar,gz,xz,zst,tar,bz2,wim,esd}','**/*Install*'],
 'media_image_matches_in_backup':['com.apple.recovery.boot/BaseSystem.dmg','com.apple.recovery.boot/BaseSystem.chunklist'],
 'media_image_matches_in_handoff':['HeliPort.dmg'],
 'archives_in_backup':['NullMoth/._1401-Mac-2.6.5.zip','NullMoth/._nullmoth-nvidia-2.6.5.tar.gz','NullMoth/1401-Mac-2.6.5.zip','NullMoth/nullmoth-nvidia-2.6.5.tar.gz'],
 'archives_in_handoff':['nullmoth-nvidia-3.1.tar.gz','原生WiFi测试-未启用/ForbiddenItlwm-0.7.0-alpha.4-Sequoia.zip'],
 'finding':'No complete offline macOS installer identified in the three requested directories. E:/mac is empty; backup has recovery BaseSystem; handoff has driver/firmware and HeliPort assets. This does not claim no installer exists elsewhere on this machine.',
 'complete_installer_evidence_required':'A complete Install macOS app with full SharedSupport payload, or Apple InstallAssistant.pkg that produces such an app, or a bootable volume made from that full installer; also record version/build and Apple download/signature provenance. DMG suffix or large file alone is insufficient.',
 'artifacts':media,'driver_archive_listing':tarinfo,
 'network_install_consequence':'A valid BaseSystem recovery copy is useful for recovery UI, but macOS installation payload is not established locally; reinstall generally requires working network and Apple servers. Installed APFS is an existing system, not a portable full installer backup.',
 'limits':['No DMG mounted or installer executed','No Apple chunklist signature or macOS system seal authenticated','No fresh publisher hash fetched in round3; matching historical records establishes continuity only']
}
assert all(row.get('recorded_before_sha_matches',True) for row in media)
emit('media-round3-evidence.json',mediareport)

sources=[
 (PREV/'upstream-v2.6.5-README.md','https://raw.githubusercontent.com/nullmoth/nvidia-macos-driver/v2.6.5/README.md','Project README saved by previous round; installer firmware framebuffer caveat at lines120-123'),
 (PREV/'upstream-1401-policy.py','https://raw.githubusercontent.com/nullmoth/1401/v2.6.5/p1401/policy.py','Saved project policy; this round does not execute it'),
 (HANDOFF/'证据/NullMoth上游核查.md','https://github.com/nullmoth/nvidia-macos-driver/releases/tag/v3.1','Historical 2026-11-29 source review; not proof of current latest version'),
 (HANDOFF/'证据/官方安装包校验.json','https://github.com/nullmoth/nvidia-macos-driver/releases/download/v3.1/nullmoth-nvidia-3.1.tar.gz','Historical publisher hash claim; actual stored tar rehashed this round'),
 (HANDOFF/'证据/离线固件来源校验.json','https://download.nvidia.com/XFree86/Linux-x86_64/620.70.06/NVIDIA-Linux-x86_64-620.70.06.run','Historical NVIDIA origin claim; actual stored run file rehashed without executing'),
 (HISTORY/'NullMoth升级准备-20261129/上游显卡支持-当前.md','https://github.com/nullmoth/nvidia-macos-driver/blob/v3.1/docs/CARD-SUPPORT.md','Saved upstream card support; current filename is historical and not a new latest check'),
 (Path('H:/NullMoth/pkgroot/BASELINE-IDENTITY.json'),None,'Local package claims tests on15.8.1/RTX5060 and lists multi-display refresh and macOS26 limits; self-reported, not this machine acceptance'),
 (Path('H:/NullMoth/1401.app/Contents/Resources/nullmoth-setup.sh'),None,'Local script read only; lines1620-1635 distinguish installer firmware framebuffer from installed direct-dGPU route; lines1368-1391 also park driver during OS upgrades'),
 (Path('H:/NullMoth/1401.app/Contents/Resources/nvidia_gsp_ids.json'),None,'Local 1401 device table maps2D19 toRTX5060 Laptop; PCI ID acceptance is not laptop physical validation'),
 (HANDOFF/'证据/GPU历史技术摘要.json',None,'Historical APFS technical extraction, driver2.6.5 and same PCI identity'),
 (HISTORY/'WiFi只读检查-20261129-2012/无线与最近启动-只读.json',None,'Historical bootguard19:41:32, system15.8.2/24H232 and RTL8125 network record'),
 (HISTORY/'APFS-只读卷核查.json',None,'Historical APFS offset, size and volume metadata; no fresh raw read in round3')
]
source_rows=[]
for p,url,note in sources:
    row=fileinfo(p);row.update({'recorded_upstream_url':url,'use_and_limit':note});source_rows.append(row)
ids=readj(Path('H:/NullMoth/1401.app/Contents/Resources/nvidia_gsp_ids.json'))
source_report={'time':datetime.datetime.now().astimezone().isoformat(),'sources':source_rows,'local_device_table_2D19':ids['ids'].get('2D19'),'local_device_table_tested_ids':ids.get('tested'),'local_device_table_identity_limit':'2D19 is in ids, but the local tested array contains only2D05 (desktopRTX5060); the table is not a laptop2D19 physical test certificate.','external_attempts':[{'tool':'web_fetch','urls':['https://raw.githubusercontent.com/nullmoth/nvidia-macos-driver/v2.6.5/README.md','https://raw.githubusercontent.com/nullmoth/nvidia-macos-driver/v2.6.5/docs/CARD-SUPPORT.md','https://github.com/nullmoth/nvidia-macos-driver/blob/v2.6.5/docs/CARD-SUPPORT.md','https://support.apple.com/en-us/101578'],'result':'Tool refused hostname resolution as non-public IP. No contents obtained.'},{'tool':'web_search','result':'HTTP400 Upstream request failed; configured Messages endpoint was local127.0.0.1:3425. Configuration unchanged.'}],'authenticity_limit':'References are project-publisher pages and existing local captures. Round3 could not obtain fresh external content or independently authenticate publisher identity, release signatures or binary provenance. NullMoth is a community project, not Apple/NVIDIA macOS driver certification. Do not treat README claims, hash self-consistency or PCI matching as universal compatibility.'}
emit('sources-and-authenticity-round3.json',source_report)
print(json.dumps({'inventory_comparison':inventory['previous_vs_current'],'media':[{k:v for k,v in x.items() if k in ['path','bytes','sha256','classification','matches_local_historical_source_record_hash']} for x in media],'complete_offline_macOS_installer_found_in_scope':False,'2D19_table':source_report['local_device_table_2D19'],'outputs':['inventory-round3-comparison.json','media-round3-evidence.json','sources-and-authenticity-round3.json']},ensure_ascii=True,indent=2))
