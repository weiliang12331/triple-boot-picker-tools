from pathlib import Path
import json,csv,re,collections,hashlib,plistlib,datetime
OUT=Path(__file__).resolve().parent;WS=OUT.parents[2]
D=json.loads((OUT/'two-efi-static.json').read_text(encoding='utf-8'));HW=json.loads((OUT/'hardware-current-sanitized.json').read_text(encoding='utf-8-sig'));SCAN=json.loads((OUT/'original-scan-pretty.json').read_text(encoding='utf-8'))['scan']
rows=[]
def row(key,name,ids,live,old,gap,kexts=(),test='S03',static='unknown',blocker=''):
    rows.append({'id':key,'hardware':name,'hardware_ids':ids.split(';') if ids else [],'live_assessment':live,'old_tahoe_assessment':old,'specific_gap':gap,'related_kexts':list(kexts),'static_status':static,'runtime_status':'not_tested_this_session','actual_binding_verified':False,'acceptance_step':test,'driver_development_blocker':blocker})
row('cpu','Core Ultra 7 255HX / 20C20T','CPUID:000C0662','CPUID0A0655仿冒、CTR2.0.2、ctrsmt=full；历史能进桌面','相同CPUID/CTR；无本机26运行证据','PLUG合成48处理器，MADT仅20启用；候选收敛0–19，不保证XCPM/调度正确',['CpuTopologyRebuild.kext','RestrictEvents.kext','SMCProcessor.kext'],'S01','defect')
row('cpu_acpi','CPU ACPI与MADT','ACPI:ACPI0007;MADT:UID0-19 enabled;MADT:UID20-47 disabled','缺少PR20–47隐藏；PLUG仍生成48个Darwin可见C000–C02F','已有28条PR隐藏且各命中1；PLUG又引入28个禁用UID','两套PLUG均与实读MADT启用集不一致；候选20处理器并保留/补齐28条原生PR隐藏',test='S01',static='defect')
row('ram','32GB DDR5-5600 2×16GB','Micron:CT16G56C46S5.C8D;PCI:8086:AE7F','OpenRuntime及内存图quirks；无需RAM专用kext','相同','Windows识别容量/频率；macOS容量/压力稳定性待测',test='S01')
row('dgpu','RTX5060 Laptop / SUBSYS1D05:6044','PCI:10DE:2D19','WEG1.7.2、acpi-wake-type；NullMoth2.6.5按历史在/L/E/AuxKC','EFI图形参数就绪不等于NullMoth3.2已安装；无26实机验收','同机15.8.2历史桌面支持继续验证；4kext加载、Metal、应用、高刷仍未知',['WhateverGreen.kext','Lilu.kext','AMFIPass.kext'],'S04')
row('igpu','Intel Graphics','PCI:8086:7D67','正确路径disable-gpu=true','相同','检查包内无此核显加速方案；禁用是绕行，不是功能适配',['WhateverGreen.kext'],'S04','unknown','需该架构显示引擎/固件/内存管理/Metal栈的真实实现，不能用ID注入替代')
row('panel','MNG007DA6-4 / 2560×1600 eDP','DISPLAY:CSW;MNG007DA6-4','Windows父设备NVIDIA；NullMoth内屏背光参数','相同','内屏直连有Windows实证；240Hz、亮度调节和macOS运行状态未验收',['BrightnessKeys.kext','WhateverGreen.kext'],'S04')
row('external_display','物理HDMI/DP/USB-C显示输出','PCI:10DE:2D19;PCI:8086:7EC2','无每个物理接口macOS测试','无测试','GameViewer虚拟显示不能当物理外屏；需逐接口EDID/热插拔/刷新测试',['WhateverGreen.kext'],'S04')
row('wifi','AX211 Wi-Fi6E / SUBSYS8086:0094','PCI:8086:7F70','AirportItlwm2.4.0衍生版启用、Info匹配；itlwm2.3.0禁用','ForbiddenItlwm0.7.0 beta.2 Tahoe启用，Darwin25.0.0–25.99.99；Info匹配','现用无限MaxKernel不保证26ABI；旧Tahoe驱动在15不会加载；关联/DHCP/传输待测',['AirportItlwm.kext','itlwm.kext','ForbiddenItlwm.kext'],'S09','pass')
row('bluetooth','AX211 Bluetooth / HS14','USB:8087:0033','IntelBluetoothFirmware2.5.0精确VID/PID匹配；IntelBTPatcher2.5.0+BlueTool2.7.3','IntelBluetoothFirmware2.5.0+BlueTool2.7.3+BTLEAdv0.9.11；无IntelBTPatcher','USB HS14未做内置255类型映射；下载固件/实际HCI/配对/唤醒均待验收',['IntelBluetoothFirmware.kext','IntelBTPatcher.kext','BlueToolFixup.kext','BTLEAdvFixup.kext'],'S09','pass')
row('awdl','AirDrop/Handoff/剪贴板/热点','PCI:8086:7F70;USB:8087:0033','现用并非本轮Forbidden/AWDL方案','beta.2与BTLE0.9.11包哈希匹配发布者清单且旧EFI内容相同；Darwin25限定','项目测AX211不等于本机；BuildCheck=verified仅ABI门槛。需真正双向传文件；项目明确WiFi Sidecar/Universal Control未支持',['ForbiddenItlwm.kext','BTLEAdvFixup.kext'],'S10')
row('ethernet','RTL8125 2.5GbE / REV05','PCI:10EC:8125','RTL812xLucy1.1.302、IOPCIPrimaryMatch命中','RTL812xLucy1.1.100命中；相对现用较旧','Windows现ConfigManagerErrorCode22=被禁用；不替代macOS故障判断。须核REV05、链路、DHCP与实传；未擅自启用Windows设备',['RTL812xLucy.kext'],'S09','pass')
row('nvme0','YMTC PC450-1TB-B / firmwareYM14D2D2','PCI:1E49:1101','原生IONVMeFamily路径+NVMeFix1.1.4辅助','相同','NVMeFix是电源修补不等于完整控制器驱动；APFS历史存在但当前休眠/掉盘/功耗未测',['NVMeFix.kext'],'S12')
row('nvme1','HYV1TBX3(HXY) / MAP1202 / firmwareSN14313','PCI:1E4B:1202','非VMD独立NVMe节点+NVMeFix1.1.4','相同','macOS绑定/省电/冷启动须测，不进行写盘基准',['NVMeFix.kext'],'S12')
row('usb_disk','SanDisk USB介质（外接）','USB:0781:55B8','依赖原生USB存储及xHCI路径','相同','G:本轮只读；未写入EFI候选，也未格式化',test='S08')
row('codec','Realtek ALC274 / SUBSYS1D05:300F','INTELAUDIO:10EC:0274','AppleALC1.9.9启用，layout39与7AD0仿冒写在错误PciRoot0x2','没有AppleALC；NMXAudio只在未安装的NullMoth3.2归档中','实际HDAS在PciRoot0x80；路径候选保留原layout39/7AD0用于孤立诊断，不能声称SST通路或板级pin配置已适配',['AppleALC.kext'],'S07','defect','需要macOS HDAS/HDEF/codec枚举、codec pin/verb dump、功放拓扑与实际录放音测试；SST模式另需DSP驱动')
row('sst','Intel SST HDAS与OED / USB Audio名下逻辑节点','PCI:8086:7F50;INTELAUDIO:8086:0222;INTELAUDIO:8086:AE50','Windows为INTELAUDIO/SST模式，class040380','NMXAudio1.0.0按class0403宽匹配，不证明DSP链路可驱动','名称中的USB Audio不是USB UAC硬件；NMXAudio归档未安装，匹配类不能证明ALC274扬声器/内麦可用',test='S07',blocker='需Intel SST/SOF IPC、固件加载/认证、DSP拓扑/音频DMA/电源文档及macOS实现；没有这些不能交付可用驱动')
row('hdmi_audio','NVIDIA HDMI/DP音频','PCI:10DE:22EB;HDAUDIO:10DE:00AD','AppleALC/WEG存在，不证明输出设备工作','NMXAudio归档宽匹配可进入probe范围，未安装','和内置ALC274分开验收；须实际外屏/接收器及音频输出',['WhateverGreen.kext','AppleALC.kext'],'S07')
for n,idv in [(0,'7F4C'),(1,'7F4D'),(2,'7F4E'),(3,'7F4F'),(4,'7F7A'),(5,'7F7B')]:
    row('i2c'+str(n),f'Intel LPSS I2C{n}',f'PCI:8086:{idv}','Legion1.1匹配7F4C–F，7F7A/B未覆盖' if n>=4 else 'Legion1.1匹配ID，但指定不存在Lake类','Legion1.2匹配全部6个ID，但指定不存在Lake类','两套VoodooI2C2.9.1二进制缺Lake元类/符号；候选仅实际触控板I2C3改精确ID+存在的通用类，其余总线不虚构下游硬件',['VoodooI2C.kext','LegionI2CArrowLake.kext'],'S05','defect')
row('touchpad','UNIW0001 HID-over-I2C / TPAD','ACPI:UNIW0001;ACPI:PNP0C50','VoodooI2CHID1、VoodooInput1.1.7；轮询参数已恢复','相同','DSDT确认I2C3、7bit地址0x2C、HID descriptor寄存器0x20；上游总线组配缺陷阻断绑定；指针/手势/中断/睡眠待实测',['VoodooI2C.kext','VoodooI2CHID.kext','VoodooI2C.kext/Contents/PlugIns/VoodooInput.kext'],'S05','defect','如通用类probe仍失败，需D0/PMCSR状态、COMP_TYPE与传输日志；需要可编译的对应源码/SDK，不能只新增匹配表称驱动')
row('gpio','ArrowLake GPIO两控制器','ACPI:INTC1082;ACPI:INTC1084','VoodooGPIO1.1无两ID；SSDT-GPI0重定义_STA但缺XSTA改名','同样无GPIO两ID；有精确GPI0改名命中1','触控板实际中断资源指向PGPI；GPI0补丁不是PGPI硬件驱动。候选修live命名配对，仍只验证轮询',['VoodooI2C.kext/Contents/PlugIns/VoodooGPIO.kext'],'S05','defect','需要ArrowLakeGPIO社区bank/pad/中断域表、pad所有权与路由资料、IRQ测试；改成其它代的ID不能补硬件实现')
row('keyboard','MSFT0001 PS/2键盘','ACPI:MSFT0001','VoodooPS2Controller/Keyboard2.3.8；只启用I2C一份VoodooInput','相同','普通按键、亮度、背光及Fn组合逐一人工验收',['VoodooPS2Controller.kext','VoodooPS2Controller.kext/Contents/PlugIns/VoodooPS2Keyboard.kext','BrightnessKeys.kext'],'S06')
row('oem_hid','Intel HID Event / OEM热键接口','ACPI:INTC10CB;HID:INTC816','BrightnessKeys可候选处理亮度键，不包含全部OEM功能','相同','风扇模式/RGB/飞行键等没有本机映射证据，不把标准PS2驱动等同OEM驱动',['BrightnessKeys.kext'],'S06')
row('usb_txhc','CPU侧xHCI TXHC','PCI:8086:7EC0','USBToolBox1.2+通用UTBDefault1.0','相同','Reset表目标PC00.XHCI，实际活动节点PC00.TXHC；至少未涵盖真实TXHC，需核命名空间/是否需reset。无逐口map',['USBToolBox.kext','UTBDefault.kext'],'S08','defect')
row('usb_xhci','PCH侧xHCI XHCI','PCI:8086:7F6E','USBToolBox1.2+通用UTBDefault1.0，XhciPortLimit=false','相同','UTBDefault仅class匹配，无ports/UsbConnector/port-count；不等于15口限制已解决或内置端口已标记',['USBToolBox.kext','UTBDefault.kext'],'S08','defect')
row('usb4','USB4主机路由器 / Type-C','PCI:8086:7EC2;ACPI:USBC000','未见机器定制Thunderbolt/USB4热插拔/供电映射','相同','USB数据、USB4隧道、DP Alt Mode、PD、两方向与热插拔分别测试；UTB不实现完整USB4栈',test='S08')
row('usb_bt_port','内置蓝牙USB口','USB:8087:0033;ACPI:PC02.XHCI.RHUB.HS14','Windows实际HS14，无明确内部255映射','相同','HS14在所有USB口/高速伴随端口取舍后仍应保留；未编造未探测端口map',['USBToolBox.kext','UTBDefault.kext'],'S08','defect')
row('camera','Chicony HD Webcam / UVC / HS08','USB:04F2:B78A;USB:04F2:B78A:MI00','Windows usbvideo/UVC候选原生AppleUSBVideoSupport','相同','枚举不等于帧流/权限/麦克风/唤醒正常；HS08内置类型未映射',test='S07')
row('camera_dfu','摄像头DFU接口','USB:04F2:B78A:MI02','无macOS DFU更新驱动证据','相同','DFU固件更新接口不属于正常相机采集必需功能；本轮不运行更新器',test='S07')
row('external_usb','外部USB口、集线器和鼠标','USB:05E3:0610;USB:05E3:0620;USB:1017:9004','原生USB Hub/HID候选','相同','当前连接仅证明已插设备；需USB2/USB3/Type-C两向逐口探测才能做准确map',['USBToolBox.kext','UTBDefault.kext'],'S08')
row('card_reader','读卡器','not_enumerated','原始扫描与现157条均未见可识别读卡器控制器','未见Sinetek-rtsx/RealtekCardReader等针对项','不猜读卡器ID/厂商；若物理有卡槽需插卡后重新只读枚举',test='S08')
row('battery','BAT0 ACPI电池','ACPI:PNP0C0A','SMCBatteryManager1.3.9依赖VirtualSMC，文件顺序正确','相同','DSDT存在BAT0/EC字段，但未运行ACPI_EC字段长度与macOS电量刷新验收；未随意加通用电池补丁',['SMCBatteryManager.kext','VirtualSMC.kext'],'S06')
row('ec','嵌入式控制器EC0','ACPI:PNP0C09','SSDT-EC另建Darwin-only ACID0001；原EC0仍保留','相同','假EC用于AppleACPIEC条件，不保证温度/电池/风扇字段已正确理解',['VirtualSMC.kext'],'S06')
row('ac','AC0电源适配器','ACPI:ACPI0003','原生ACPI+SMCBatteryManager候选','相同','需插拔充电器时确认ExternalConnected/电池状态刷新',['SMCBatteryManager.kext'],'S06')
row('fans','5个ACPI风扇控制节点','ACPI:PNP0C0B:FAN0-FAN4','SMCSuperIO存在但不等于Tongfang EC风扇控制','相同','FAN0–4是5个ACPI对象，不能推断5个物理风扇；无转速/控制曲线实证',['SMCSuperIO.kext'],'S06',blocker='需本机EC寄存器协议/互斥与保留位、转速/温度校准；不得盲写EC驱动风扇')
row('thermals','热区/IPF电源管理','PCI:8086:AD03;ACPI:INTC1042;ACPI:INTC1062;ACPI:INTC1063;ACPI:THERMALZONE','SMCProcessor提供候选传感器；Intel IPF Windows设备未有对应完整macOS驱动','相同','CPU功耗、温度、调频和风扇闭环未验收；强制boost并非省电保证',['SMCProcessor.kext','SMCSuperIO.kext'],'S06')
row('sleep','盖子/电源/睡眠按钮与S0待机','ACPI:PNP0C0D;ACPI:PNP0C0C;ACPI:PNP0C0E;ACPI:INT33A1','FADT LOW_POWER_S0_IDLE_CAPABLE=true；不能承诺S3','相同','用户禁止重启/睡眠，本轮不触发；macOS合盖/唤醒涉及GPU/USB/蓝牙/EC，尚无完整验收',test='S06')
row('als','环境光传感器','not_enumerated','SMCLightSensor1.3.9存在','相同','原始/当前扫描未证实物理ALS；装kext不证明存在或可用',['SMCLightSensor.kext'],'S06')
row('smbus','SMBus','PCI:8086:7F23','SSDT-SBUS与原生PCI候选','相同','无逐传感器SPD/电源设备驱动证据，不把总线枚举当全部下游支持',test='S03')
row('rtc','AWAC/RTC/HPET/系统计时器','ACPI:ACPI000E;ACPI:PNP0103;ACPI:PNP0100','SSDT-RTCAWAC Darwin设置STAS=1','相同','表能解析不保证RTC资源/睡醒走时稳定；仅只读查运行态',test='S02')
row('bridges','双PCI根桥与PCIe根端口','ACPI:PNP0A08;PCI:8086:7D2D;PCI:8086:AE10;PCI:8086:7F0C;PCI:8086:AE4D;PCI:8086:AE4E;PCI:8086:7F34;PCI:8086:7F3D;PCI:8086:7F3E;PCI:8086:7EC4;PCI:8086:7EC5','原生IOPCIFamily基础；DisableIoMapper、DMAR删除','相同','当前API未见DMAR可能已被OC删除；不是原始BIOS的VT-d状态证明；不需要为每个桥写空壳kext',test='S03')
row('npu','Intel AI Boost NPU','PCI:8086:AD1D','未见适用macOS驱动','相同','在所查EFI/NullMoth包中未实现NPU能力；CoreML不会因Intel驱动ID匹配而自动利用此NPU',test='S03',blocker='需NPU固件、命令/内存/DMA/同步与电源ABI及macOS用户态计算接口、签名/实机编译运行环境')
row('gna','Intel GNA加速器','PCI:8086:AE4C','未见适用macOS驱动','相同','功能未适配，不影响CPU通用计算的存在',test='S03',blocker='需GNA硬件/固件/提交队列和用户态API资料与macOS实现/实机测试')
row('mei','Intel MEI','PCI:8086:7F68','无本机MEI业务macOS驱动证据','相同','不为仅Windows管理业务强行造匹配；若具体需求需给服务/ABI',test='S03')
row('serial_spi','UART/SPI/Flash控制器','PCI:8086:7F28;PCI:8086:7F2B;PCI:8086:7F24;PCI:8086:AE23','未见这些控制器专用macOS驱动','相同','UART/SPI未确认用户态用途或下游外设；Flash控制器不应作日常驱动写入目标',test='S03')
row('platform_resources','OEM ACPI/WMI/资源节点/EAH/PMT','ACPI:INOU0000;ACPI:PNP0C14;ACPI:PNP0C02;ACPI:INTC109F;ACPI:INT340E;PCI:8086:7F2F;PCI:8086:AD0D;ACPI:NVDA0820','通用平台枚举不等于OEM功能','相同','PMT AD0D在旧扫描和当前PresentOnly均存在；所查EFI未提供其专用业务接口，OEM功能协议未知',test='S03')
row('tpm','TPM2.0','ACPI:MSFT0101','无Apple Secure Enclave功能映射','相同','Windows TPM不能当Apple T2/SEP；不与SIP/SecureBootModel混淆',test='S02')
# Link exact related kext metadata, including restrictions and non-Apple dependencies.
for r in rows:
    r['efi_details']={label:[{k:x.get(k) for k in ['BundlePath','Enabled','CFBundleIdentifier','CFBundleVersion','MinKernel','MaxKernel','OSBundleLibraries','personalities','info_sha256']} for x in d['kexts'] if x['BundlePath'] in r['related_kexts']] for label,d in D.items()}
    r['evidence']=['hardware-current-sanitized.json','original-scan-pretty.json','two-efi-static.json']
    if r['id'] in ['cpu_acpi','cpu','gpio','touchpad']:r['evidence']+=['binary-acpi-verification.json','current-dsdt.dsl']
# Device ID parsing and explicit Info personality matching. A match is NOT runtime binding.
def identity(d):
    s=d['InstanceHardware'] or '';m=re.search(r'VEN_([0-9A-F]{4}).*DEV_([0-9A-F]{4})',s,re.I)
    if m:return int(m[1],16),int(m[2],16)
    m=re.search(r'VID_([0-9A-F]{4}).*PID_([0-9A-F]{4})',s,re.I)
    return (int(m[1],16),int(m[2],16)) if m else (None,None)
def match_tokens(s,value):
    for token in str(s).split():
        try:
            vals=token.split('&');base=int(vals[0],16);mask=int(vals[1],16) if len(vals)>1 else 0xffffffff
            if value&mask==base&mask:return token
        except ValueError:pass
    return None
def matching(d,label):
    ven,dev=identity(d);ident=(dev<<16)|ven if ven is not None else None;found=[]
    names=' '.join([d.get('InstanceHardware') or '',*(d.get('HardwareIds') or []),*(d.get('CompatibleIds') or [])]).upper()
    for k in D[label]['kexts']:
        if not k['Enabled']:continue
        for pn,p in k.get('personalities',{}).items():
            hits=[]
            if ident is not None and d['InstanceHardware'].startswith('PCI\\'):
                for field in ['IOPCIMatch','IOPCIPrimaryMatch']:
                    if field in p:
                        tok=match_tokens(p[field],ident)
                        if tok:hits.append(field+'='+tok)
                cls=next((re.search(r'CC_([0-9A-F]{6})',x,re.I) for x in (d.get('HardwareIds') or []) if re.search(r'CC_([0-9A-F]{6})',x,re.I)),None)
                if cls and 'IOPCIClassMatch'in p:
                    tok=match_tokens(p['IOPCIClassMatch'],int(cls[1],16)<<8)
                    if tok:hits.append('IOPCIClassMatch='+tok)
            if ident is not None and d['InstanceHardware'].startswith('USB\\') and p.get('idVendor')==ven and p.get('idProduct')==dev:hits.append(f'USB VID/PID={ven:04X}:{dev:04X}')
            inm=p.get('IONameMatch',[]);inm=[inm] if isinstance(inm,str) else inm
            for n in inm:
                if n.upper() in names:hits.append('IONameMatch='+n)
            if hits:found.append({'bundle':k['BundlePath'],'version':k.get('CFBundleVersion'),'personality':pn,'matches':hits,'IOClass':p.get('IOClass'),'KernelRange':[k['MinKernel'],k['MaxKernel']],'runtime_binding_verified':False})
    return found
def groups(d):
    s=(d['InstanceHardware'] or '').upper();ven,dev=identity(d);idstr=f'{ven:04X}:{dev:04X}' if ven is not None else ''
    found=[r['id'] for r in rows if any(idstr and h.endswith(':'+idstr) for h in r['hardware_ids'])]
    if found:return found
    for r in rows:
        for h in r['hardware_ids']:
            if h.startswith(('ACPI:','HID:')) and h.split(':',1)[1].upper() in s:return [r['id']]
    if 'GENUINEINTEL'in s:return ['cpu','cpu_acpi']
    if 'UNIW0001'in s:return ['touchpad']
    if 'INTC816'in s:return ['oem_hid']
    if s.startswith('USB\\ROOT_HUB'):return ['usb_txhc','usb_xhci']
    if 'HID_DEVICE_SYSTEM_VHF'in s or 'CONVERTEDDEVICE'in s:return ['virtual_hid']
    if s.startswith('HID\\VID_1017'):return ['external_usb']
    return ['platform_resources']
devices=[]
for n,d in enumerate(HW['Devices'],1):
    g=groups(d);ref=[r for r in rows if r['id']in g]
    devices.append({'row':n,**d,'capability_rows':g,'live_static_matches':matching(d,'live'),'old_tahoe_static_matches':matching(d,'old_tahoe'),'static_status':'not_applicable' if g==['virtual_hid'] else ('defect' if any(r['static_status']=='defect'for r in ref)else'unknown'),'runtime_status':'not_tested_this_session','interpretation':'Static personality/ID candidate only; macOS binding has not been observed. Virtual HID children are not additional physical devices.'})
# Every original inventory entry retains an explicit disposition, including historical-only and software entries.
oldcoverage=[]
for cat,entries in SCAN.items():
    if cat in ['Motherboard','BIOS','CPU','Chassis','Battery'] or not isinstance(entries,dict):continue
    for name,p in entries.items():
        if not isinstance(p,dict):continue
        did=p.get('Device ID','').replace('-',':').upper();acpi=p.get('Device','').upper()
        matches=[d['row']for d in devices if (did and (lambda z:z[0]is not None and f'{z[0]:04X}:{z[1]:04X}'==did)(identity(d))) or (acpi and acpi in (d['InstanceHardware']or'').upper())]
        if p.get('Bus Type')in ['ROOT','SWD','BTHENUM','ACPI_HAL']:disp='software_or_remote_peer_not_an_additional_local_hardware_driver_requirement'
        elif matches:disp='matched_current_present_hardware'
        elif cat=='Storage Drives':disp='covered_by_storage_capability_rows'
        elif cat=='Monitor':disp='covered_by_panel_row_and_prior_monitor_parent_evidence'
        elif did=='8086:AD0D':disp='historical_scan_only_not_present_now'
        else:disp='not_uniquely_matched_review_original_entry_do_not_guess'
        oldcoverage.append({'category':cat,'name':name,'source_properties':p,'current_device_rows':matches,'disposition':disp})
meta={'schema_version':1,'created':datetime.datetime.now().astimezone().isoformat(),'scope':'Independent Windows read-only static audit. pass means only the stated static check passed. No current macOS runtime tests.','live_config_sha256':D['live']['config_sha256'],'old_tahoe_config_sha256':D['old_tahoe']['config_sha256'],'capability_count':len(rows),'present_device_count':len(devices),'capabilities':rows}
(OUT/'hardware-efi-matrix.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'all-present-devices-matrix.json').write_text(json.dumps({'scope':meta['scope'],'devices':devices},ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'original-inventory-coverage.json').write_text(json.dumps(oldcoverage,ensure_ascii=False,indent=2),encoding='utf-8')
for name,data,fields in [('hardware-efi-matrix.csv',rows,['id','hardware','hardware_ids','static_status','runtime_status','live_assessment','old_tahoe_assessment','specific_gap','related_kexts','acceptance_step','driver_development_blocker']),('all-present-devices-matrix.csv',devices,['row','Name','Class','Status','InstanceHardware','LocationPaths','capability_rows','static_status','runtime_status','live_static_matches','old_tahoe_static_matches'])]:
    with (OUT/name).open('w',encoding='utf-8-sig',newline='')as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
        for d in data:w.writerow({k:json.dumps(v,ensure_ascii=False)if isinstance(v,(dict,list))else v for k,v in d.items()if k in fields})
# Standalone complete kext catalog contains only safe matching/dependency metadata.
kcat=[]
for label,d in D.items():
    for k in d['kexts']:
        p=Path(d['root'])/'OC/Kexts'/k['BundlePath']/k['PlistPath'];info=plistlib.loads(p.read_bytes())
        kcat.append({'efi':label,**k,'OSBundleCompatibleVersion':info.get('OSBundleCompatibleVersion')})
(OUT/'kext-catalog.json').write_text(json.dumps(kcat,ensure_ascii=False,indent=2),encoding='utf-8')
with (OUT/'kext-catalog.csv').open('w',encoding='utf-8-sig',newline='')as f:
    fields=['efi','index','BundlePath','Enabled','CFBundleIdentifier','CFBundleVersion','OSBundleCompatibleVersion','MinKernel','MaxKernel','OSBundleLibraries','personalities','info_sha256'];w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
    for d in kcat:w.writerow({k:json.dumps(v,ensure_ascii=False)if isinstance(v,(dict,list))else v for k,v in d.items()if k in fields})
md=['# 硬件 → 现用 / 旧 Tahoe EFI 逐项矩阵','',meta['scope'],'','“静态通过”仅指对应的文件、匹配或依赖检查；每项当前 macOS 运行验收均未执行。','', '| 项目 / ID | 现用 EFI | 旧 Tahoe EFI | 具体缺口 / 下一步 |','|---|---|---|---|']
for r in rows:md.append('| '+r['hardware']+' / '+'; '.join(r['hardware_ids'])+' | '+r['live_assessment']+' | '+r['old_tahoe_assessment']+' | '+r['specific_gap']+' |')
(OUT/'硬件逐项矩阵.md').write_text('\n'.join(md)+'\n',encoding='utf-8')
blockers=[{'capability':r['hardware'],'ids':r['hardware_ids'],'blocker':r['driver_development_blocker'],'status':'No new executable driver was implemented or claimed usable.'} for r in rows if r['driver_development_blocker']]
(OUT/'driver-development-blockers.json').write_text(json.dumps(blockers,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'capabilities':len(rows),'present_devices':len(devices),'kext_entries':len(kcat),'original_entries':len(oldcoverage),'capability_static_counts':dict(collections.Counter(r['static_status']for r in rows)),'source_coverage_counts':dict(collections.Counter(x['disposition']for x in oldcoverage))},ensure_ascii=False,indent=2))
