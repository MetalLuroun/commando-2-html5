"""One local source plus the C2 campaign overlay becomes a stand-alone H5 client.
No legacy player, browser, local server, Steam or network needed by the converter.
"""
import argparse, os, shutil, subprocess, sys
from pathlib import Path
import prepare, convert, package

HERE=Path(__file__).resolve().parent

def cli():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('campaign',type=Path,help='existing, isolated 1.4.4 changes')
    p.add_argument('lab',type=Path,help='new private output directory')
    p.add_argument('--package-icon',type=Path,help='also build both clients on macOS')
    p.add_argument('--expect-assets',help='optional build ID for reproducibility checks')
    a=p.parse_args()
    for k in ('source','campaign','lab'):
        setattr(a,k,getattr(a,k).expanduser().resolve())
    if not __debug__:p.error('do not disable Python assertions')
    if a.lab.exists() or 'steamapps' in str(a.lab).lower():p.error('choose a new work directory outside Steam')
    if any(x==a.lab or x in a.lab.parents for x in [a.campaign,HERE.parent,a.source]):p.error('choose an isolated destination')
    if package.digest(a.source)!=convert.HASH:p.error('different C2 source revision')
    if a.package_icon and (sys.platform!='darwin' or a.package_icon.suffix!='.icns' or not a.package_icon.is_file()):
        p.error('the combined release needs a Mac and an existing application icon')
    if a.expect_assets and not a.expect_assets.startswith('C2H5-'):p.error('invalid build ID')
    return a

def run(a):
    os.umask(0o077)
    env=dict(os.environ,CGO_ENABLED='0',GOWORK='off',GOFLAGS='',GOMAXPROCS='2',GOMEMLIMIT='200MiB',GOPROXY='off')
    web=a.lab/'web'
    overlay=a.campaign/'app'
    plans=overlay/'internal/game'
    web.mkdir(parents=True)
    # Keep peak memory bounded. Each compiler pass exits before the next.
    compiler=[sys.executable,'-B']
    for script,args in [('art.py',['--source',a.source,'--dest',web/'art']),
                        ('audio.py',[a.source,'-o',web/'audio']),
                        ('convert.py',[a.source,plans,web])]:
        subprocess.run(compiler+[HERE/script]+args,check=True,env=env)
    tools=a.lab/'tools'
    (tools/'internal/game').mkdir(parents=True)
    for item in ['art.go','library.go','armory.go','lettering.go','host.c2p','solo.c2p','view.c2p']:
        shutil.copyfile(plans/item,tools/'internal/game'/item)
    shutil.copyfile(HERE/'menu.go',tools/'menu.go')
    (tools/'go.mod').write_text('module c2duo\n\ngo 1.26\n')
    subprocess.run(['go','run','-mod=readonly','-trimpath','-buildvcs=false','menu.go',a.source,web],
                   check=True,cwd=tools,env=env)
    for item in prepare.CODE+['actions.js']:
        shutil.copyfile(HERE.parent/'web'/item,web/item)
    prepare.prepare(a)
    client=a.lab/'client'
    build=package.check_ui(client)
    if a.expect_assets and a.expect_assets!=build:raise ValueError(('Different assets',build,a.expect_assets))
    print('Content verified',build,flush=True)
    (a.lab/'bin').mkdir()
    if a.package_icon:
        os.environ.update(GOPROXY='off',GOMAXPROCS='2',GOMEMLIMIT='200MiB')
        package.create(a.lab,'private',a.package_icon.resolve(),a.campaign/'LICENSE')
    else:
        subprocess.run(['go','build','-mod=readonly','-trimpath','-buildvcs=false','-ldflags=-s -w',
                        '-o',a.lab/'bin'/('C2H5.exe' if sys.platform=='win32' else 'C2H5'),'./cmd/client'],
                       check=True,env=env,cwd=client)
    if package.digest(a.source)!=convert.HASH:raise ValueError('source changed')

if __name__=='__main__':
    run(cli())
