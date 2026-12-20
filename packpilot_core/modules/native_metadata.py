"""Normalize resources only on newly generated, unsigned Windows launchers."""
import json
from pathlib import Path
import stat


def dotnet_resource_switches(metadata, icon):
    """Let the SDK embed resources before constructing the apphost/bundle."""
    def escape(value):
        value=str(value).replace('%','%25')
        for char in (';',',','$','@'):
            value=value.replace(char,'%'+format(ord(char),'02X'))
        return value
    return ['-p:'+key+'='+escape(value) for key,value in (
        ('ApplicationIcon',icon),('Product',metadata['name']),('Company',metadata['publisher']),
        ('Version',metadata['version']),('FileVersion',metadata['version']))]


def icon_matches(executable, icon):
    import pefile
    import struct
    data=Path(icon).read_bytes()
    if len(data)<6 or data[:4]!=b'\x00\x00\x01\x00':return False
    count=struct.unpack_from('<H',data,4)[0]
    expected=[]
    for index in range(count):
        size,offset=struct.unpack_from('<II',data,6+16*index+8)
        expected.append(data[offset:offset+size])
    pe=pefile.PE(str(executable),fast_load=True)
    try:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_RESOURCE']])
        resources=getattr(getattr(pe,'DIRECTORY_ENTRY_RESOURCE',None),'entries',[])
        icons={}
        groups=[]
        for resource in resources:
            if resource.id==3:
                for entry in resource.directory.entries:
                    value=entry.directory.entries[0].data.struct
                    icons[entry.id]=pe.get_data(value.OffsetToData,value.Size)
            elif resource.id==14:
                for entry in resource.directory.entries:
                    value=entry.directory.entries[0].data.struct
                    groups.append(pe.get_data(value.OffsetToData,value.Size))
        if not groups:return False
        group=groups[0]
        actual=[icons.get(struct.unpack_from('<H',group,6+14*i+12)[0])
                for i in range(struct.unpack_from('<H',group,4)[0])]
        if not expected or len(actual)!=len(expected) or any(value is None for value in actual):return False
        if actual==expected:return True
        # Compilers may re-encode the PNG/DIB frames without changing artwork.
        from PySide6.QtGui import QImage
        def pixels(blob, fields):
            single=struct.pack('<HHH',0,1,1)+struct.pack('<BBBBHHII',*fields,len(blob),22)+blob
            image=QImage.fromData(single)
            if image.isNull():return None
            image=image.convertToFormat(QImage.Format_RGBA8888)
            return image.width(),image.height(),bytes(image.constBits())
        for index,(first,second) in enumerate(zip(expected,actual)):
            expected_fields=struct.unpack_from('<BBBBHH',data,6+16*index)
            actual_fields=struct.unpack_from('<BBBBHH',group,6+14*index)
            first_pixels=pixels(first,expected_fields)
            if first_pixels is None or first_pixels!=pixels(second,actual_fields):return False
        return True
    finally:pe.close()


def ensure_generated_identity(executable, metadata, icon, *, work_root):
    from packaging_contract import verify_pe_metadata
    try:
        result=verify_pe_metadata(executable,metadata)
    except ValueError:
        result=None
    if result is None or not icon_matches(executable,icon):
        result=normalize_generated_launcher(executable,metadata,icon,work_root=work_root)
    if not icon_matches(executable,icon):
        raise ValueError('Seçilen uygulama simgesinin EXE içine gömüldüğü doğrulanamadı.')
    return {**result,'selected_icon_verified':True}


def normalize_generated_launcher(executable, metadata, icon, *, work_root=None):
    import pefile
    from PyInstaller.utils.win32 import icon as icon_writer, versioninfo
    from generic_windows_setup import write_version_info
    from packaging_contract import verify_pe_metadata
    from local_source_prepare import _path_has_link_component
    from path_safety import resolve_existing
    executable = Path(executable)
    if _path_has_link_component(executable):
        raise ValueError('Başlatıcı yolu bağlantı içeremez.')
    if work_root is not None and not resolve_existing(executable).is_relative_to(resolve_existing(work_root)):
        raise ValueError('Yalnız geçici çalışma alanındaki yeni başlatıcı düzenlenebilir.')
    if executable.stat().st_nlink != 1:
        raise ValueError('Başka dosyayla bağlı başlatıcı değiştirilmez.')
    pe = pefile.PE(str(executable))
    try:
        certificate = pe.OPTIONAL_HEADER.DATA_DIRECTORY[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_SECURITY']]
        if certificate.Size:
            raise ValueError('İmza içeren EXE’nin metaverisi değiştirilmez; imza öncesi paketleme tarifi gerekli.')
        versions = []
        for resource in getattr(getattr(pe, 'DIRECTORY_ENTRY_RESOURCE', None), 'entries', []):
            if resource.id == 16:
                for name in resource.directory.entries:
                    identifier = name.id if name.id is not None else str(name.name)
                    versions.extend((identifier, language.id) for language in name.directory.entries)
        overlay = pe.get_overlay()
    finally:
        pe.close()
    # jpackage marks its finished image read-only. This is an unsigned, single-
    # link file created in our workspace, never the installed JDK launcher.
    executable.chmod(executable.stat().st_mode | stat.S_IWRITE)
    version_file = executable.parent / 'pilotage-version-resource.txt'
    write_version_info(version_file, metadata['name'], metadata['version'], metadata['publisher'],
                       description=metadata.get('description'), url=metadata.get('url', ''))
    info = versioninfo.load_version_info_from_text_file(str(version_file))
    icon_writer.CopyIcons_FromIco(str(executable), [str(icon)])
    handle = versioninfo.win32api.BeginUpdateResource(str(executable), 0)
    try:
        # Update every language variant; leaving stock JDK tables is misleading.
        for name, language in versions or [(1, 0)]:
            versioninfo.win32api.UpdateResource(handle, 16, name, info.toRaw(), language)
    except BaseException:
        versioninfo.win32api.EndUpdateResource(handle, 1)
        raise
    else:
        versioninfo.win32api.EndUpdateResource(handle, 0)
    if overlay:
        pe = pefile.PE(str(executable), fast_load=True)
        try:
            after = pe.get_overlay()
        finally:
            pe.close()
        if not after:
            with executable.open('ab') as stream:
                stream.write(overlay)
        elif after != overlay:
            raise ValueError('EXE metaverisi güncellenirken ek dosya verisi değişti.')
    version_file.unlink()
    result = verify_pe_metadata(executable, metadata)
    print('GENERATED_LAUNCHER_METADATA_VERIFIED=' + json.dumps(result, ensure_ascii=True), flush=True)
    return result

