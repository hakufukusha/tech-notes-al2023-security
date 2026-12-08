#!/usr/bin/env python3
"""Fixed commands for this disposable lab; never uses AWS credentials or remote Docker."""
import datetime, json, os, pathlib, subprocess, sys, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIMA = '/private/tmp/tech-notes-lima-runtime/bin/limactl'
VM = 'al23-lab'
CONTAINER = 'tech-notes-al23-20261204'
IMAGE = 'public.ecr.aws/amazonlinux/amazonlinux@sha256:5c38fd85b00ce8c094315d9b71f671f880052314a22bd25f1a027821bf61d9d7'
ENV = {**os.environ, 'LIMA_HOME': '/private/tmp/tn-al23-vm'}
N = [LIMA, 'shell', '--workdir=/tmp', VM, 'sudo', 'nerdctl', '--namespace', 'tech-notes-al23']

def run(name, args, timeout=1800):
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    path = ROOT / 'logs' / (stamp + '-' + name + '.log')
    started = datetime.datetime.now(datetime.timezone.utc).isoformat()
    print(name, flush=True)
    start = time.monotonic()
    with path.open('w') as f:
        f.write('$ ' + json.dumps(args, ensure_ascii=False) + '\n')
        f.flush()
        p = subprocess.run(args, env=ENV, stdout=f, stderr=subprocess.STDOUT, timeout=timeout)
    record = dict(name=name, command=args, started_utc=started,
                  ended_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  elapsed_seconds=round(time.monotonic()-start,3), exit_code=p.returncode,
                  log=str(path.relative_to(ROOT)))
    with (ROOT/'logs/commands.jsonl').open('a') as f:
        f.write(json.dumps(record,ensure_ascii=False)+'\n')
    print(json.dumps(record,ensure_ascii=False), flush=True)
    print(path.read_text()[-4500:], flush=True)
    if p.returncode: raise SystemExit(p.returncode)

task = sys.argv[1]
def export():
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    remote='/tmp/tn-al23-evidence-'+stamp
    run('results-to-vm',N+['cp',CONTAINER+':/lab/evidence',remote])
    run('results-to-host',[LIMA,'copy','-r',VM+':'+remote,str(ROOT/'results'/('export-'+stamp))])
if task == 'preflight':
    run('vm-os',[LIMA,'shell','--workdir=/tmp',VM,'uname','-a'])
    run('nerdctl-info',N+['info'])
elif task == 'pull':
    run('pull-base',N+['pull',IMAGE])
    run('image-inspect',N+['image','inspect',IMAGE])
elif task == 'create':
    run('create-container',N+['run','-d','--name',CONTAINER,'--cpus=2','--memory=2g',
        '--pids-limit=256',IMAGE,'sleep','infinity'])
    run('container-inspect',N+['inspect',CONTAINER])
    run('container-os',N+['exec',CONTAINER,'bash','-lc',
        'cat /etc/os-release; rpm -q system-release; cat /etc/dnf/vars/releasever 2>/dev/null || true; uname -m'])
elif task == 'bootstrap':
    run('baseline-install',N+['exec',CONTAINER,'dnf','install','-y',
        '--releasever=2023.12.20261120','nodejs22','nodejs24','openssl','python3',
        'tomcat10','java-17-amazon-corretto-devel','tar','gzip','xz','procps-ng'])
    run('installed-layout',N+['exec',CONTAINER,'bash','-lc',
        'rpm -q nodejs22 nodejs24 openssl openssl-libs tomcat10 tomcat10-lib; rpm -ql tomcat10 tomcat10-lib; command -v node-22 node-24 java python3; ldd /usr/bin/node-24'])
elif task == 'copy':
    for file in ('experiment.py','node-probe.cjs','openssl-probe.py'):
        run('copy-'+file,[LIMA,'copy',str(ROOT/'scripts'/file),VM+':/tmp/'+file])
        run('container-copy-'+file,N+['cp','/tmp/'+file,CONTAINER+':/tmp/'+file])
elif task == 'experiment':
    run('experiment',N+['exec',CONTAINER,'python3','-u','/tmp/experiment.py'])
elif task == 'measure-and-export':
    try:
        run('experiment',N+['exec',CONTAINER,'python3','-u','/tmp/experiment.py'])
    finally:
        export()
elif task == 'retry-and-export':
    run('copy-corrected-experiment',[LIMA,'copy',str(ROOT/'scripts/experiment.py'),VM+':/tmp/experiment.py'])
    run('copy-corrected-container',N+['cp','/tmp/experiment.py',CONTAINER+':/tmp/experiment.py'])
    try:
        run('experiment',N+['exec',CONTAINER,'python3','-u','/tmp/experiment.py'])
    finally:
        export()
elif task == 'export':
    run('results-to-vm',N+['cp',CONTAINER+':/lab/evidence','/tmp/tn-al23-evidence'])
    run('results-to-host',[LIMA,'copy','-r',VM+':/tmp/tn-al23-evidence',str(ROOT/'results')])
elif task == 'stop':
    run('stop-container',N+['stop',CONTAINER])
    run('stop-vm',[LIMA,'stop',VM])
elif task == 'finalize-and-stop':
    run('executed-code-receipt',N+['exec',CONTAINER,'sha256sum','/tmp/experiment.py','/tmp/node-probe.cjs','/tmp/openssl-probe.py'])
    run('openssl-rpm-changelog',N+['exec',CONTAINER,'rpm','-q','--changelog','openssl'])
    run('container-pid1',N+['exec',CONTAINER,'cat','/proc/1/comm'])
    run('stop-container',N+['stop',CONTAINER])
    run('stop-vm',[LIMA,'stop',VM])
else: raise SystemExit('Unknown fixed task')
