"""Conservative, generic compiler-log milestones for stage-four work estimates.

These are estimates of completed *work segments*, never compiler-reported
percentages. A line only moves progress after its success text is observed.
"""
import re


class BuildLogMilestones:
    def __init__(self):
        self.completed = set()
        self.executables = 0
        self.last_fraction = 0.

    def accept(self, line):
        """Return a monotonic fraction and label, or None if no new proof."""
        line = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', str(line)).strip()
        key = None
        fraction = 0.
        label = ''
        if re.search(r'(?:✓|\b)\s*built in\s+[\d.]+\s*s\b', line, re.I):
            key, fraction, label = 'web-built', .10, 'Web veya eklenti derlemesi tamamlandı'
        elif re.search(r'Building Analysis\b.*\bcompleted successfully\b', line, re.I):
            key, fraction, label = 'analysis', .22, 'Python bağımlılık analizi tamamlandı'
        elif re.search(r'Building PYZ\b.*\bcompleted successfully\b', line, re.I):
            key, fraction, label = 'pyz', .32, 'Python modül arşivi tamamlandı'
        elif re.search(r'Building PKG\b.*\bcompleted successfully\b', line, re.I):
            key, fraction, label = 'pkg', .42, 'Python paket arşivi tamamlandı'
        elif re.search(r'Building (?:EXE|COL)\b.*\bcompleted successfully\b', line, re.I):
            self.executables += 1
            key = f'executable-{self.executables}'
            fraction = min(.63, .48 + .05 * self.executables)
            label = 'Derlenmiş Windows bileşeni tamamlandı'
        elif re.search(r'^\s*Compressing Setup program executable\s*$', line, re.I):
            key, fraction, label = 'setup-compression', .80, 'Kurulum dosyasının sıkıştırılması başladı'
        elif re.search(r'^Successful compile\s*\(\d+[,.]\d+\s*sec\)', line, re.I):
            key, fraction, label = 'setup-compiled', .94, 'Windows Setup derlemesi tamamlandı'
        elif line.startswith('SOURCE_RECIPE_SETUP_VERIFIED='):
            key, fraction, label = 'setup-verified', .97, 'Windows Setup dosyası doğrulandı'
        elif re.search(r'^\s*--\s*Configuring done\b', line, re.I):
            key, fraction, label = 'cmake-configured', .20, 'CMake yapılandırması tamamlandı'
        elif re.search(r'^\s*--\s*Generating done\b', line, re.I):
            key, fraction, label = 'cmake-generated', .30, 'CMake derleme dosyaları üretildi'
        elif re.search(r'Linking (?:CXX|C) executable\b', line, re.I):
            key, fraction, label = 'native-linked', .72, 'Yerel C/C++ yürütülebilir dosyası bağlandı'
        elif re.search(r'Finished\s+[\'"]?release[\'"]?\s+(?:profile|\[optimized\])', line, re.I):
            key, fraction, label = 'cargo-release', .72, 'Rust release derlemesi tamamlandı'
        elif re.search(r'\bRestore complete\b', line, re.I):
            key, fraction, label = 'dotnet-restore', .22, '.NET bağımlılıkları geri yüklendi'
        elif re.search(r'\[INFO\]\s*BUILD SUCCESS\b', line, re.I) or re.search(r'\bBUILD SUCCESSFUL\b', line, re.I):
            key, fraction, label = 'jvm-built', .72, 'JVM derlemesi tamamlandı'
        elif re.search(r'Built build[\\/]windows\b', line, re.I):
            key, fraction, label = 'flutter-built', .72, 'Flutter Windows derlemesi tamamlandı'
        elif '[SuccessX]' in line:
            key, fraction, label = 'nim-built', .72, 'Nim derlemesi tamamlandı'
        elif re.search(r'^Linking\s+.*\.exe\s*$', line, re.I):
            key, fraction, label = 'fpc-linked', .72, 'Lazarus/FPC yürütülebilir dosyası bağlandı'
        if key is None or key in self.completed:
            return None
        self.completed.add(key)
        if fraction <= self.last_fraction:
            return None
        self.last_fraction = fraction
        return fraction, label
