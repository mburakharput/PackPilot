"""Shared source-transfer limits for local GitHub PR and sync workflows."""

MAX_FILES = 1500
MAX_TOTAL_BYTES = 150 * 1024 * 1024
MAX_SINGLE_FILE_BYTES = 25 * 1024 * 1024
WARN_REMAINING_FILES = 100
WARN_REMAINING_BYTES = 15 * 1024 * 1024


def validate_source_size(file_count, total_bytes):
    if file_count > MAX_FILES or total_bytes > MAX_TOTAL_BYTES:
        raise ValueError('Kaynak dosya sayısı veya toplam boyut sınırını aşıyor.')
    return (MAX_FILES - file_count <= WARN_REMAINING_FILES or
            MAX_TOTAL_BYTES - total_bytes <= WARN_REMAINING_BYTES)
