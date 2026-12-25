"""Validation and permission rules for sales-order payment attachments."""
import base64
import binascii

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_ENCODED_BYTES = 4 * ((MAX_FILE_BYTES + 2) // 3)
MAX_REQUEST_BYTES = MAX_ENCODED_BYTES + 8192


def permitted(user):
    return bool(user and user.get('role') in ('admin', 'operator')
                and user.get('sales_job') in (None, '', 'sales', 'manager', 'finance'))


def validate_file(filename, encoded):
    if not isinstance(filename, str) or not isinstance(encoded, str):
        raise ValueError('请检查文件名称和内容')
    name = filename.replace('\\', '/').split('/')[-1].strip()
    if not name or len(name) > 200 or any(ord(char) < 32 or ord(char) == 127 for char in name):
        raise ValueError('文件名无效，请修改后重试')
    if not encoded or len(encoded) > MAX_ENCODED_BYTES:
        raise ValueError('文件须为 5 MB 以内的 PDF、PNG 或 JPEG')
    try:
        content = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError('文件内容无效，请重新选择') from None
    if not 0 < len(content) <= MAX_FILE_BYTES:
        raise ValueError('文件须为 5 MB 以内的 PDF、PNG 或 JPEG')
    file_type = ('application/pdf' if content.startswith(b'%PDF-') else
                 'image/png' if content.startswith(b'\x89PNG\r\n\x1a\n') else
                 'image/jpeg' if content.startswith(b'\xff\xd8\xff') else None)
    if not file_type:
        raise ValueError('文件格式须为 PDF、PNG 或 JPEG')
    return name, file_type, content
