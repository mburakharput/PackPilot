import json
import pytest
from project_icon_discovery import discover


def reader(files):
    return lambda name: files[name].encode()


@pytest.mark.parametrize('files,expected',[
 ({'App.csproj':'<Project><PropertyGroup><ApplicationIcon>assets/icon.ico</ApplicationIcon></PropertyGroup></Project>','assets/icon.ico':''},'assets/icon.ico'),
 ({'src/app.rc':'IDI_APP ICON "app.ico"','src/app.ico':''},'src/app.ico'),
 ({'package.json':json.dumps({'build':{'win':{'icon':'brand.png'},'directories':{'buildResources':'art'}}}),'art/brand.png':''},'art/brand.png'),
 ({'src/main/resources/icon.png':''},'src/main/resources/icon.png'),
 ({'pilotage-package.json':'{"icon":"branding/custom.svg"}','branding/custom.svg':'','icon.ico':''},'branding/custom.svg'),
])
def test_declared_project_icons_across_technologies(files,expected):
    assert discover(files,reader(files))==expected


def test_unrelated_extension_and_framework_icons_are_not_application_icons():
    files={'extensions/addon/icon.ico':'','app/favicon.ico':'','node_modules/pkg/icon.png':''}
    assert discover(files,reader(files)) is None


def test_ambiguous_native_icons_need_explicit_choice():
    files={'a.rc':'A ICON "a.ico"\nB ICON "b.ico"','a.ico':'','b.ico':''}
    with pytest.raises(ValueError,match='Birden fazla'):
        discover(files,reader(files))
