"""Run once per deployment before creating the database or starting db-mcp."""
from pathlib import Path
import os
import secrets


CREDENTIALS = {
    'db-server/.env.admin': 'POSTGRES_PASSWORD',
    'db-server/.env.writer': 'DB_PASSWORD',
    'db-server/.env.dsh': 'DSH_OPERATOR_PASSWORD',
    'db-mcp/.env.dsh': 'DSH_MCP_TOKEN',
}


def prepare(root):
    values = set()
    for file, name in CREDENTIALS.items():
        path = root / file
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            key, _, value = path.read_text('utf8').strip().partition('=')
            if key != name or not value or '\n' in value:
                raise SystemExit(f'Check {name} in {path}')
            print(f'Kept {path}')
        else:
            value = secrets.token_urlsafe(36)
            with os.fdopen(fd, 'w', encoding='ascii', newline='\n') as dest:
                dest.write(f'{name}={value}\n')
            print(f'Created {path}')
        if value in values:
            raise SystemExit('Database and service credentials must be distinct')
        values.add(value)


if __name__ == '__main__':
    prepare(Path(__file__).resolve().parents[1])
