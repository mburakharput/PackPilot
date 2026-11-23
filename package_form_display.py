"""Human-facing packaging captions; never change application IDs or source identity."""
from project_display_names import readable_name


def display_name(value):
    """Use the shared, display-only resolver across packaging and catalogs."""
    return readable_name(value)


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
