"""JVM selective dispatch, literal evidence, unsafe data and adapter parity."""
from pathlib import Path
from zipfile import ZipFile

from source_intelligence_router import detect_families
from source_intelligence_catalog import catalogue
from source_intelligence import inspect_local_identity, inspect_zip_identity


def scan(files):
    return catalogue(files, files.get)


def vals(info, group, field):
    return [v['value'] for v in info['groups'][group] if v['field'] == field]


POM = '''<project xmlns="http://maven.apache.org/POM/4.0.0">
<modelVersion>4.0.0</modelVersion><groupId>org.example</groupId>
<artifactId>desktop-client</artifactId><version>2.3.1</version>
<name>Desktop Client</name><description>JavaFX desktop</description>
<properties><maven.compiler.release>21</maven.compiler.release></properties>
<modules><module>backend</module></modules>
<dependencies>
<dependency><groupId>org.openjfx</groupId><artifactId>javafx-controls</artifactId><version>21.0.2</version></dependency>
<dependency><groupId>org.junit.jupiter</groupId><artifactId>junit-jupiter</artifactId><version>5.10</version></dependency>
</dependencies>
<build><plugins><plugin><artifactId>javafx-maven-plugin</artifactId></plugin>
<plugin><artifactId>maven-surefire-plugin</artifactId></plugin></plugins></build>
</project>'''


def test_maven_identity_framework_dependencies_and_tests():
    d = scan({'pom.xml': POM})
    assert d['routing']['deep_readers_invoked'] == ['jvm']
    assert 'Desktop Client' in vals(d, 'architecture', 'declared_name')
    assert '2.3.1' in vals(d, 'architecture', 'version')
    assert 'org.openjfx:javafx-controls:21.0.2' in vals(d, 'dependencies', 'maven')
    assert 'JavaFX' in vals(d, 'architecture', 'framework')
    assert 'JUnit' in vals(d, 'quality', 'test_system')
    assert 'maven-surefire-plugin' in vals(d, 'quality', 'test_system')
    assert 'backend' in vals(d, 'structure', 'module')
    assert '21' in vals(d, 'dependencies', 'toolchain_maven.compiler.release')
    assert not d['execution_authorized']


def test_gradle_kotlin_compose_and_spring():
    d = scan({'settings.gradle.kts': 'rootProject.name = "Control Center"\ninclude(":app")',
              'app/build.gradle.kts': '''plugins {
 id("org.jetbrains.kotlin.jvm")
 id("org.jetbrains.compose")
 id("org.springframework.boot")
}
group = "org.acme"
version = "1.5.0"
dependencies {
 implementation("org.springframework.boot:spring-boot-starter-web:3.4.0")
 testImplementation("org.junit.jupiter:junit-jupiter:5.11.0")
}
''',
              'gradle.properties': {'org.gradle.jvmargs': '-Xmx2g', 'version': '1.5.0'}})
    assert d['routing']['deep_readers_invoked'] == ['jvm']
    assert 'Control Center' in vals(d, 'architecture', 'declared_name')
    assert ':app' in vals(d, 'structure', 'module')
    assert 'Kotlin' in vals(d, 'architecture', 'framework')
    assert 'Compose Multiplatform' in vals(d, 'architecture', 'framework')
    assert 'Spring Boot' in vals(d, 'architecture', 'framework')
    assert 'JUnit' in vals(d, 'quality', 'test_system')
    assert 'org.acme' in vals(d, 'architecture', 'group_id')


def test_java_only_does_not_invoke_other_readers():
    called=[]
    d = catalogue({'module/pom.xml'}, lambda p: called.append(p) or POM)
    assert called == ['module/pom.xml']
    assert d['routing']['deep_readers_invoked'] == ['jvm']
    assert detect_families({'README.md', 'some/pom.xml.example'}) == {}


def test_multi_technology_jvm_electron():
    d = scan({'pom.xml': POM, 'ui/package.json': {'name': 'frontend', 'dependencies': {'react': '^19'}}})
    assert d['routing']['deep_readers_invoked'] == ['javascript', 'jvm']
    assert 'JavaFX' in vals(d, 'architecture', 'framework')
    assert 'React' in vals(d, 'architecture', 'framework')


def test_maven_xml_entities_and_dynamic_coordinates_rejected():
    malicious = '''<!DOCTYPE project [<!ENTITY steal SYSTEM "file:///etc/passwd">]><project><name>&steal;</name></project>'''
    d=scan({'pom.xml': malicious})
    assert not vals(d,'architecture','declared_name')
    dynamic = '''<project><name>${env.SECRET}</name><version>${revision}</version>
    <dependencies><dependency><groupId>org.example</groupId><artifactId>${secret}</artifactId></dependency></dependencies></project>'''
    d=scan({'pom.xml': dynamic})
    assert not vals(d,'architecture','declared_name')
    assert not vals(d,'architecture','version')
    assert not vals(d,'dependencies','maven')


def test_gradle_script_not_executed_or_interpolated():
    script='''version = System.getenv("SECRET")
version = "${secret}"
plugins { id("org.jetbrains.kotlin.jvm") }
exec { commandLine("curl", "example.org") }
'''
    d=scan({'build.gradle.kts':script})
    assert 'secret' not in str(d['groups']).lower()
    assert not vals(d,'architecture','version')
    assert not d['execution_authorized'] and not d['publish_authorized']


def test_conditional_maven_profiles_not_unconditional():
    d=scan({'pom.xml': '<project><profiles><profile><id>release</id><name>NOT PRODUCT NAME</name></profile></profiles></project>'})
    assert 'NOT PRODUCT NAME' not in vals(d, 'architecture', 'declared_name')
    assert 'release' in vals(d,'build','conditional_profile')


def test_gradle_invalid_paths_do_not_get_read():
    calls=[]
    d=catalogue({'../pom.xml','C:/pom.xml','gradle.properties','README.md'}, lambda p: calls.append(p) or {})
    assert not any('..' in item or ':' in item for item in calls)
    assert d['inventory_file_count'] == 2


def test_local_zip_parity(tmp_path: Path):
    root=tmp_path/'source'; (root/'server').mkdir(parents=True)
    (root/'pom.xml').write_text(POM,encoding='utf8')
    (root/'server'/'settings.gradle.kts').write_text('rootProject.name = "Server"',encoding='utf8')
    archive=tmp_path/'jvm.zip'
    with ZipFile(archive,'w') as z:
        for p in root.rglob('*'):
            if p.is_file(): z.write(p,p.relative_to(root).as_posix())
    a=inspect_local_identity(root)
    b=inspect_zip_identity(archive)
    assert a['capabilities']==b['capabilities']
    assert any(e['value']=='Desktop Client' and e['rule']=='maven.name' for e in a['evidence'])


def test_non_jvm_project_no_gradle_reads():
    calls=[]
    d=catalogue({'Cargo.toml'},lambda p: calls.append(p) or {'package':{'name':'a'}})
    assert d['routing']['deep_readers_invoked']==['rust']
    assert not vals(d,'build','system') or 'Gradle' not in vals(d,'build','system')


def test_gradle_root_display_name_selected_by_profile(tmp_path: Path):
    root=tmp_path/'desktop'; root.mkdir()
    (root/'settings.gradle.kts').write_text('rootProject.name = "Kotlin Masaüstü"\n',encoding='utf8')
    (root/'build.gradle.kts').write_text('plugins { id("org.jetbrains.compose") }\nversion = "2.4.0"',encoding='utf8')
    doc=inspect_local_identity(root)
    assert doc['identity']['name']=='Kotlin Masaüstü'
    assert doc['identity']['version']=='2.4.0'
    assert any(e['source']=='settings.gradle.kts' and e['value']=='Kotlin Masaüstü' for e in doc['evidence'])
