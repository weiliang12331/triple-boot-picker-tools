"""Export actual production RAM compositor pixels, without firmware or devices."""
from pathlib import Path
from datetime import datetime
import hashlib, json, os, shutil, subprocess
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
BASE=Path('D:/DSH/triboot-snap-build-20261208')
RUN=BASE/('preview-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
RUN.mkdir(exist_ok=False)
(RUN/'src').mkdir(); (RUN/'native-tests').mkdir()
for p in (ROOT/'src').iterdir():
    if p.is_file(): shutil.copyfile(p,RUN/'src'/p.name)
shutil.copyfile(ROOT/'native-tests/render_check.c',RUN/'native-tests/render_check.c')
shutil.copyfile(ROOT/'stage/EFI/TribootSnap/assets.bin',RUN/'assets.bin')
code=r'''#define main unused_render_suite_main
#include "render_check.c"
#undef main
static void save_ppm(APP *a,const char *path)
{
    FILE *out=fopen(path,"wb"); UINTN n;
    if(!out) fatal("preview file open");
    fprintf(out,"P6\n%u %u\n255\n",a->Frame.Width,a->Frame.Height);
    for(n=0;n<(UINTN)a->Frame.Width*a->Frame.Height;++n) {
        PIXEL p=a->Frame.Pixels[n]; unsigned char rgb[3]={p.Red,p.Green,p.Blue};
        if(fwrite(rgb,1,3,out)!=3) fatal("preview write");
    }
    if(fclose(out)) fatal("preview close");
}
int main(int argc,char **argv)
{
    APP *a=malloc(sizeof(*a)); UINT32 i; char path[64];
    if(argc!=2 || !a) fatal("preview usage");
    setup(a,argv[1],1280,800);
    for(i=0;i<5;++i) {
        RECT full={0,0,1280,800};
        reset_state(a,1000000,EFI_FALSE);
        a->Selection=i; a->DefaultSelection=0;
        tbui_motion_init(&a->MainX,(INT64)i*CAROUSEL_SPACING*FP);
        draw_region(a,full); draw_status(a,full); draw_counter(a,15,full);
        snprintf(path,sizeof(path),"main-%u.ppm",i); save_ppm(a,path);
    }
    { RECT full={0,0,1280,800};
      reset_state(a,1000000,EFI_TRUE); draw_region(a,full); draw_status(a,full);
      save_ppm(a,"tools.ppm"); }
    release(a); free(a); return failures?1:0;
}
'''
(RUN/'native-tests/preview.c').write_text(code,encoding='utf-8')
env=os.environ.copy()
for k in ('CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH','OBJC_INCLUDE_PATH','INCLUDE','LIB','LIBPATH','CL','_CL_','LINK'): env.pop(k,None)
env['ZIG_LIB_DIR']=r'D:\Administrator\MyDocuments\deepseek-harness\default-workspace\triple-boot-prep-20261206\postinstall-2033\usb-motion-ui-20261207\tools\zig-x86_64-windows-0.14.1\lib'
for k,name in (('ZIG_GLOBAL_CACHE_DIR','global'),('ZIG_LOCAL_CACHE_DIR','local'),('TEMP','tmp'),('TMP','tmp')):
    (RUN/name).mkdir(exist_ok=True); env[k]=str(RUN/name)
cmd=[str(BASE/'zig.exe'),'cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-ffunction-sections','-fdata-sections','-Wl,--gc-sections',str(RUN/'native-tests/preview.c'),'-o',str(RUN/'preview.exe')]
subprocess.run(cmd,cwd=RUN,env=env,check=True)
subprocess.run([str(RUN/'preview.exe'),str(RUN/'assets.bin')],cwd=RUN,env=env,check=True)
OUT=ROOT/'preview'; OUT.mkdir(exist_ok=False)
for p in RUN.glob('*.ppm'):
    with Image.open(p) as image: image.save(OUT/(p.stem+'.png'))
report={'status':'PRODUCTION_RAM_COMPOSITOR_PREVIEWS','sourceSHA256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'src').iterdir() if p.is_file()},'run':str(RUN),'output':str(OUT),'firmwareExecuted':False,'usbAccessed':False,'physicalUEFITest':False}
(OUT/'preview-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report,ensure_ascii=False))
