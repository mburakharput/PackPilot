"""Declarative nested Next standalone + Electron delivery through common Inno gates."""
import json
import re
import shutil
from pathlib import Path
from uuid import uuid4


def stage_desktop_app(source, app_dir, version, publisher):
    """Derive packaging metadata in an isolated copy, preserving tested inputs.

    Keep the generated app below the existing excluded build directory so the
    Electron dependency collector can still walk up to project node_modules.
    """
    from electron_project import relative
    from local_source_prepare import copy_project, _path_has_link_component
    source = Path(source)
    original = source / relative(app_dir)
    generated = source / 'build' / ('pilotage-electron-app-' + uuid4().hex)
    if _path_has_link_component(original) or _path_has_link_component(generated):
        raise ValueError('Electron hazırlık yolunda bağlantı reddedildi')
    generated.parent.mkdir(exist_ok=True)
    copy_project(original, generated)
    package_path = generated / 'package.json'
    package = json.loads(package_path.read_bytes())
    package['version'] = version
    package['author'] = {'name': publisher}
    package_path.write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding='utf-8')
    from operation_control import bind
    bind(source=generated)
    return generated


def public_fields(root):
    import yaml
    names = set()
    for path in sorted((Path(root)/'.github/workflows').glob('*.y*ml')):
        if path.is_symlink() or path.stat().st_size > 1024*1024: continue
        data = yaml.safe_load(path.read_text(encoding='utf-8-sig'))
        jobs = data.get('jobs',{}) if isinstance(data,dict) else {}
        for job in jobs.values():
            for step in job.get('steps',[]) if isinstance(job,dict) else []:
                env = step.get('env',{}) if isinstance(step,dict) else {}
                for key in env if isinstance(env,dict) else []:
                    if (isinstance(key,str) and key.startswith('NEXT_PUBLIC_') and key != 'NEXT_PUBLIC_APP_VERSION'
                            and not any(word in key for word in ('SECRET','PASSWORD','PRIVATE','SERVICE_ROLE'))):
                        names.add(key)
    return tuple(sorted(names))


def tool_specs(root, desktop):
    specs = {}
    missing = [name for name,key in (('electron','electron_locked'),('electron-builder','builder_locked')) if not desktop[key]]
    workflows = []
    for path in sorted((Path(root)/'.github/workflows').glob('*.y*ml')):
        if not path.is_symlink() and path.stat().st_size <= 1024*1024:
            workflows.append(path.read_text(encoding='utf-8-sig'))
    text = '\n'.join(workflows)
    for name in missing:
        versions = set(re.findall(r'(?<![\w-])'+re.escape(name)+r'@(\d+(?:\.\d+){0,2})(?![\w.^~-])',text))
        if len(versions) != 1:
            raise ValueError(name+' için kaynakta tek bir açık araç sürümü gerekli.')
        specs[name] = next(iter(versions))
    package = json.loads((Path(root)/'package.json').read_bytes())
    deps = {key for group in ('dependencies','devDependencies') for key in package.get(group,{})}
    if re.search(r'npx\s+--yes\s+tsx\s+--test',text) and 'tsx' not in deps:
        specs['tsx'] = 'latest'  # The generated lockfile pins the actual resolved version.
    return specs


def plan(root, work, desktop):
    issues = []
    if not (root/'package-lock.json').is_file(): issues.append('Birleşik Node projesinde package-lock.json gerekli.')
    try:
        tools = tool_specs(root,desktop)
    except ValueError as exc:
        tools = {}
        issues.append(str(exc))
    resources = desktop['config_data'].get('extraResources', [])
    origins = {item.get('from') for item in resources if isinstance(item,dict)} if isinstance(resources,list) else set()
    if '.next/standalone' not in origins or desktop['app_dir']+'/node.exe' not in origins:
        issues.append('Bu birleşik tarifte standalone sunucu ve dış Node çalışma zamanı eşlemeleri açıkça gerekli.')
    return {'technology':'electron','engine':'Next.js + Electron','steps':[
        ['node.exe','--version'],['npm.cmd','ci'],['npm.cmd','run','build']],
        'output_kind':'electron-installer-candidate','candidate_only':True,'release_eligible':False,
        'issues':issues,'recipe_candidates':[desktop['config']],'selection_required':False,
        'selected_recipe':desktop['config'],'temporary_tools':tools,
        'phases':['locked dependencies','project tests','Next standalone','Node/static/public resources',
                  'Electron unpacked runtime','common Inno Setup','integrity and cleanup']}


def _cli(module_root, package_name):
    from electron_project import relative
    folder = module_root/'node_modules'/package_name
    data = json.loads((folder/'package.json').read_bytes())
    bin_value = data.get('bin')
    value = bin_value.get(package_name) if isinstance(bin_value,dict) else bin_value
    return folder/relative(value)


def build(args, work, source, env, *, runner, cancelled=None):
    from electron_project import inspect_project, relative
    from generic_windows_setup import choose_icon, create_installer, installer_compiler
    from native_metadata import normalize_generated_launcher
    from packaging_contract import emit_progress, pe_architecture
    from build_receipt import sha256
    from candidate_validation import verify_candidate
    from local_source_prepare import _file_manifest, _path_has_link_component
    from runtime_payload_adapters import prepare_nextjs_standalone
    desktop = inspect_project(source)
    specs = tool_specs(source,desktop)
    if specs and not getattr(args,'allow_build_tool_downloads',False):
        raise ValueError('Geçici derleme araçları için indirme izni gerekli: '+', '.join(name+'@'+value for name,value in specs.items()))
    from generic_windows_setup import FALLBACK_ICON
    icon = choose_icon(source,args.icon)
    if icon == FALLBACK_ICON:
        from project_brand_icon import prepare_automatic_icon
        icon = prepare_automatic_icon(source, work)
    if args.package_format == 'portable':
        raise ValueError('Bu birleşik tarife tek dosya taşınabilir EXE desteği doğrulanmadı; Setup seçin.')
    compiler = installer_compiler('setup')
    node, npm = shutil.which('node.exe'), shutil.which('npm.cmd')
    if not node or not npm: raise ValueError('Node.js ve npm.cmd gerekli.')
    if pe_architecture(Path(node)) != 'x64': raise ValueError('Bu masaüstü tarifi için gerçek x64 Node çalışma zamanı gerekli.')
    child_env = {**env,'NEXT_TELEMETRY_DISABLED':'1','NEXT_PUBLIC_APP_VERSION':args.version,
                 'CSC_IDENTITY_AUTO_DISCOVERY':'false'}
    child_env.update(ELECTRON_CACHE=str(work/'electron-cache'),
                     electron_config_cache=str(work/'electron-cache'),
                     ELECTRON_BUILDER_CACHE=str(work/'builder-cache'),
                     npm_config_cache=str(work/'npm-cache'))
    for name in ('CSC_LINK','CSC_KEY_PASSWORD','WIN_CSC_LINK','WIN_CSC_KEY_PASSWORD'):
        child_env.pop(name,None)
    print('[3] Birleşik projenin bağımlılıkları ve testleri hazırlanıyor',flush=True)
    # Phase 3: only confirmed command completions advance the estimate.
    # These allocations are a work-budget forecast, NOT percent of npm/Next internals.
    def verified_step(phase, offset, share, label):
        print('BUILD_WORK_STEP=' + json.dumps({'phase': phase, 'label': label}, ensure_ascii=False), flush=True)
        emit_progress(phase, 1, 1, 'steps', work_offset=offset, work_share=share)

    emit_progress('technology-build')
    runner([node,'--version'],source,env=child_env)
    verified_step('node-runtime-checked', 0., .05, 'Node.js çalışma zamanı doğrulandı')
    runner([npm,'ci'],source,env=child_env)
    verified_step('locked-dependencies-installed', .05, .55, 'Kilitli proje bağımlılıkları kuruldu')
    tools = work/'desktop-build-tools'
    module_roots = {name:source for name in ('electron','electron-builder','tsx')}
    if specs:
        tools.mkdir()
        (tools/'package.json').write_text(json.dumps({'name':'pilotage-isolated-desktop-tools','version':'1.0.0',
                                                     'private':True,'devDependencies':specs}),encoding='utf-8')
        runner([npm,'install','--package-lock-only','--ignore-scripts','--no-audit','--no-fund',
                '--registry=https://registry.npmjs.org'],tools,env=child_env)
        runner([npm,'ci','--no-audit','--no-fund','--registry=https://registry.npmjs.org'],tools,env=child_env)
        for name in specs: module_roots[name]=tools
        args.build_tools.append({'tool':'isolated desktop dependencies','lock_sha256':sha256(tools/'package-lock.json')})
    verified_step('desktop-build-tools-ready', .60, .15, 'Electron derleme araçları doğrulandı')
    for name in ('electron','electron-builder'):
        package = module_roots[name]/'node_modules'/name/'package.json'
        data = json.loads(package.read_bytes())
        args.build_tools.append({'tool':name,'version':data['version']})
    if 'tsx' in specs:
        child_env['PILOTAGE_TSX_BIN']=str(_cli(module_roots['tsx'],'tsx'))
        child_env['PILOTAGE_NODE_BIN']=node
    # Execute the existing fingerprinted test contract, not arbitrary workflow scripts.
    from profile_test_cli import execute
    from process_tree import run_owned_command
    from test_recipes import describe
    def test_runner(command, **options):
        if len(command)>3 and Path(command[0]).stem.lower()=='npx' and command[1:3]==['--yes','tsx'] and child_env.get('PILOTAGE_TSX_BIN'):
            command=[node,child_env['PILOTAGE_TSX_BIN'],*command[3:]]
        isolated = options.pop('env', None)
        actual_env = {**child_env, **(isolated if isolated is not None else {})}
        actual_env.pop('PILOTAGE_CONTROL_FILE', None)
        actual_env.pop('PILOTAGE_CONTROL_TOKEN', None)
        return run_owned_command(command,env=actual_env,timeout=900,cancelled=cancelled,**options)
    def test_progress(completed, total):
        emit_progress('project-test-commands', completed, total, 'tests',
                      work_offset=.75, work_share=.24)

    from generic_job_evidence import expect_next_type_declarations, profile_passed
    if getattr(args, '_preverified_source_tests', False):
        print('PROJECT_TESTS_REUSED=Next.js/Electron kaynak testleri önceki Test Merkezi kanıtından kullanıldı.',flush=True)
        args.project_test_plan = [{'mode': 'reused-test-center', 'source_verified': True}]
    else:
        print('PROJECT_TESTS_STARTED=next-electron-recipe', flush=True)
        test_evidence = execute('generic-project', source, '', runner=test_runner,
                                source_analysis=False, on_command_passed=test_progress)
        profile_passed(test_evidence)
        args.project_test_plan = [{'mode':test_evidence['mode'], 'command_count':test_evidence['command_count'],
                                  'fingerprints':test_evidence['fingerprints']}]
    verified_recipe = describe(source,'generic-project','')
    print('PROJECT_TESTS_PASSED=Birleşik masaüstü projesinin gerçek test tarifi geçti.',flush=True)
    verified_step('project-tests-passed', .75, .25, 'Gerçek proje testleri başarıyla tamamlandı')
    print('[4] Next.js + Electron masaüstü paketi hazırlanıyor',flush=True)
    emit_progress('nextjs-build-started')
    expect_next_type_declarations()
    runner([npm,'run','build'],source,env=child_env)
    verified_step('nextjs-build-complete', 0., .42, 'Next.js üretim derlemesi tamamlandı')
    standalone = source/'.next/standalone'
    if not (standalone/'server.js').is_file(): raise ValueError('Next standalone server.js eksik.')
    _file_manifest(standalone)
    # Restore production dependencies as required by a separately packaged Next server.
    for name in ('package.json','package-lock.json'): shutil.copy2(source/name,standalone/name)
    runner([npm,'ci','--omit=dev','--prefix',str(standalone)],source,env=child_env)
    if not (standalone/'node_modules/next/package.json').is_file(): raise ValueError('Paketlenecek Next çalışma zamanı eksik.')
    verified_step('nextjs-runtime-restored', .42, .14, 'Next.js üretim bağımlılıkları hazır')
    staged = prepare_nextjs_standalone(source,source/'.next',work/'next-server-payload')
    app_directory = stage_desktop_app(source, desktop['app_dir'], args.version, args.publisher)
    data = desktop['config_data']
    resources = data.get('extraResources')
    if not isinstance(resources,list): raise ValueError('Birleşik tarifte açık extraResources gerekli.')
    generated = []
    server_target = None
    node_target = None
    runtime_targets = []
    for item in resources:
        if not isinstance(item,dict) or not isinstance(item.get('from'),str) or not isinstance(item.get('to'),str):
            raise ValueError('Kaynak aktarımı açık from/to içermeli.')
        origin, target = relative(item['from']), relative(item['to'])
        path = source/origin
        if origin == '.next/standalone':
            path=staged
            server_target=target
        elif origin == '.next/standalone/node_modules':
            path=staged/'node_modules'
        elif origin == desktop['app_dir']+'/node.exe':
            path = app_directory / 'node.exe'
            shutil.copy2(node,path)
            node_target=target
        elif origin == desktop['app_dir']+'/server-runtime.json':
            path = app_directory / 'server-runtime.json'
            names=public_fields(source)
            if not names or any(not child_env.get(key) for key in names): raise ValueError('Açık çalışma zamanı yapılandırması eksik.')
            path.write_text(json.dumps({key:child_env[key] for key in names}),encoding='utf-8')
            runtime_targets.append((target,sha256(path)))
        if _path_has_link_component(path) or not path.exists(): raise ValueError('Electron kaynağı eksik veya bağlantılı: '+origin)
        entry={**item,'from':str(path),'to':target}
        generated.append(entry)
    if server_target is None or node_target is None: raise ValueError('Next standalone ve Node kaynak eşlemesi gerekli.')
    derived_files, _ = _file_manifest(app_directory)
    output = work/'electron-unpacked'
    electron_version=json.loads((module_roots['electron']/'node_modules/electron/package.json').read_bytes())['version']
    files = data.get('files',['**/*'])
    if not isinstance(files,list) or any(not isinstance(value,str) for value in files):
        raise ValueError('Electron files yalnız güvenli göreli kalıplar içermeli.')
    for value in files: relative(value.removeprefix('!'))
    config={'appId':args.delivery_identity['app_id'],'productName':args.name,'executableName':args.name,
            'directories':{'app':str(app_directory),'output':str(output)},
            'files':files,'extraResources':generated,'asar':True,'npmRebuild':False,
            'electronVersion':electron_version,'forceCodeSigning':False,
            'win':{'target':['dir'],'icon':str(icon),'signAndEditExecutable':True}}
    config_path=work/'electron-common-config.json'
    config_path.write_text(json.dumps(config,ensure_ascii=False,indent=2),encoding='utf-8')
    verified_step('electron-inputs-prepared', .56, .10, 'Electron kaynakları ve yapılandırması hazır')
    runner([node,str(_cli(module_roots['electron-builder'],'electron-builder')),'--win','dir','--x64',
            '--config',str(config_path),'--publish','never'],source,env=child_env)
    if _file_manifest(app_directory)[0] != derived_files:
        raise ValueError('Türetilmiş Electron paketleme girdileri derleme sırasında değişti.')
    from local_source_prepare import _source_fingerprint
    args.derived_input_evidence = {'kind': 'electron-packaging-copy',
        'source_app_directory': desktop['app_dir'], 'sha256': _source_fingerprint(derived_files),
        'changes': ['version', 'author', 'bundled-node', 'public-runtime-settings']}
    folders=list(output.glob('*-unpacked'))
    if len(folders)!=1: raise ValueError('Tek Electron unpacked çıktısı gerekli.')
    folder=folders[0]
    executable=folder/(args.name+'.exe')
    resources_root=folder/'resources'
    from release_config_binding import copy_payload
    copy_payload(args, source, resources_root)
    if not (resources_root/'app.asar').is_file():
        raise ValueError('Nihai Electron paketinde uygulama arşivi eksik.')
    verified_step('electron-runtime-packaged', .66, .24, 'Electron masaüstü çalışma zamanı oluşturuldu')
    if not (resources_root/server_target/'server.js').is_file() or not (resources_root/server_target/'node_modules/next/package.json').is_file():
        raise ValueError('Nihai Electron paketinde Next sunucusu/çalışma zamanı eksik.')
    if not (resources_root/node_target).is_file() or sha256(resources_root/node_target)!=sha256(Path(node)):
        raise ValueError('Nihai Electron paketinde Node çalışma zamanı eksik veya değişmiş.')
    for target,digest in runtime_targets:
        if not (resources_root/target).is_file() or sha256(resources_root/target)!=digest:
            raise ValueError('Nihai Electron paketinde açık çalışma zamanı ayarları eksik veya değişmiş.')
    from next_runtime_checks import verify_next_resolution
    resolution = verify_next_resolution(resources_root/node_target, resources_root/server_target,
                                        runner=runner, cwd=folder, env=child_env)
    from native_metadata import ensure_generated_identity
    args.application_metadata=ensure_generated_identity(executable,args.delivery_identity,icon,work_root=work)
    evidence=verify_candidate(folder,'electron-app')
    if describe(source,'generic-project','') != verified_recipe: raise ValueError('Derleme sırasında test sözleşmesi değişti.')
    args.preverified_project_recipe=verified_recipe
    args.runtime_payload_evidence={**resolution,'technology':'electron','frameworks':['nextjs'],'bundled_node':True,
        'node_sha256':sha256(resources_root/node_target),
        'server_sha256':sha256(resources_root/server_target/'server.js'),'inventory_sha256':evidence['inventory_sha256'],
        'installation_tested':False,'launch_tested':False,'release_eligible':False}
    args.build_tools.append({'tool':'Inno Setup','path':str(compiler)})
    verified_step('electron-payload-verified', .90, .07, 'Electron paket bütünlüğü doğrulandı')
    installer = create_installer(work,executable,folder,args.name,args.version,args.publisher,icon,compiler,
                            metadata=args.delivery_identity,cancelled=cancelled)
    verified_step('windows-installer-built', .97, .03, 'Windows kurulum dosyası üretildi')
    return installer
