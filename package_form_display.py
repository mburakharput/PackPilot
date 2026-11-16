"""Human-facing packaging captions; never change application IDs or source identity."""
import re

# Explicitly confirmed public display names for otherwise ASCII-only project IDs.
_DISPLAY_OVERRIDES = {'ogretmenasistani': 'Öğretmen Asistanı'}


def display_name(value):
    """Preserve authored Turkish names, and humanize machine-style identifiers."""
    text = str(value or '').strip()
    if not text:
        return ''
    key = re.sub(r'[\s_\-]+', '', text).casefold()
    if key in _DISPLAY_OVERRIDES:
        return _DISPLAY_OVERRIDES[key]
    if ' ' in text:
        return text
    text = re.sub(r'(?<=[a-zçğıöşü])(?=[A-ZÇĞİÖŞÜ])', ' ', text)
    return re.sub(r'[_-]+', ' ', text).strip()


def technology_description(label):
    technology = str(label or '').strip()
    if 'Next.js' in technology and 'Electron' in technology:
        return 'Next.js web arayüzünü oluşturur; Electron uygulamayı Windows masaüstünde çalıştırır.'
    if technology.startswith('Next.js'):
        return 'Next.js: Web arayüzü ve uygulama altyapısı.'
    if technology.startswith('Electron'):
        return 'Electron: Web tabanlı arayüzü masaüstünde çalıştırır.'
    if technology.startswith('Python'):
        return 'Python: Uygulama Python ile geliştirilmiştir.'
    if technology.startswith('.NET'):
        return '.NET: Uygulama Microsoft .NET ile geliştirilmiştir.'
    if technology.startswith('Java'):
        return 'Java: Uygulama Java ile geliştirilmiştir.'
    return 'Algılanan proje teknolojisi; paketleme yöntemi derleme sırasında doğrulanır.'
