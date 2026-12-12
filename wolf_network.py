"""Network measurements and versioned DNS recovery records."""
import contextlib
from datetime import datetime, timezone
import http.client
import ipaddress
import json
import os
from pathlib import Path
import secrets
import socket
import statistics
import struct
import tempfile
import time
import uuid

import wolf_network_windows as windows


PING_TARGET = '1.1.1.1'
SPEED_HOST = 'speed.cloudflare.com'
PROVIDERS = {
    'Cloudflare': ('1.1.1.1', '1.0.0.1'),
    'Google': ('8.8.8.8', '8.8.4.4'),
    'Quad9': ('9.9.9.9', '149.112.112.112'),
}
DNS_NAMES = ('www.microsoft.com', 'www.ietf.org', 'www.wikipedia.org',
             'www.cloudflare.com', 'www.mozilla.org')
MIB = 1024 ** 2


class Cancelled(Exception):
    pass


class Notice(Exception):
    """A message already represented in the UI translations."""


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def check_cancel(stop):
    if stop.is_set():
        raise Cancelled


def ping_summary(samples):
    replies = [sample for sample in samples if sample is not None]
    deltas = [abs(a - b) for a, b in zip(samples, samples[1:])
              if a is not None and b is not None]
    return {
        'sent': len(samples), 'received': len(replies),
        'loss_pct': 100 * (1 - len(replies) / len(samples)) if samples else None,
        'average_ms': statistics.mean(replies) if replies else None,
        'jitter_ms': statistics.mean(deltas) if deltas else None,
    }


def measure_ping(stop, emit, count, target):
    samples = []
    for index in range(count):
        check_cancel(stop)
        sample = windows.ping(target)
        samples.append(sample)
        emit('ping', sample)
        if index < count - 1 and stop.wait(0.25):
            raise Cancelled
    return {'target': target, **ping_summary(samples), 'samples_ms': samples}


def stream_ping(stop, emit, target):
    while not stop.is_set():
        start = time.monotonic()
        emit('ping', windows.ping(target))
        stop.wait(max(0, 1 - (time.monotonic() - start)))
    raise Cancelled


def adapter_for_route(inventory):
    return next((a for a in inventory['adapters'] if a['index'] == inventory['active']), None)


def diagnose(stop, emit):
    started = utc_now()
    inventory = windows.inventory()
    check_cancel(stop)
    ping = measure_ping(stop, emit, 8, PING_TARGET)
    time_start = time.monotonic()
    try:
        with socket.create_connection((PING_TARGET, 443), timeout=3):
            tcp = round((time.monotonic() - time_start) * 1000, 1)
    except OSError:
        tcp = None
    check_cancel(stop)
    dns = windows.resolve_system_dns(DNS_NAMES[0])
    return {'timestamp_utc': started, 'icmp': ping, 'tcp_ms': tcp, 'system_dns': dns,
            'inventory': inventory}


def dns_answer_present(response, offset, count):
    for _ in range(count):
        while offset < len(response):
            length = response[offset]
            offset += 1
            if length == 0:
                break
            if length & 0xc0 == 0xc0:
                if offset >= len(response):
                    return False
                offset += 1
                break
            if length > 63 or offset + length > len(response):
                return False
            offset += length
        if offset + 10 > len(response):
            return False
        record_type, record_class, _, length = struct.unpack_from('!HHIH', response, offset)
        offset += 10
        if offset + length > len(response):
            return False
        if (record_type, record_class, length) == (1, 1, 4):
            return True
        offset += length
    return False


def dns_query(server, name, timeout=1.5, port=53):
    """Time an A lookup on the selected DNS server over UDP."""
    request_id = secrets.randbits(16)
    question = b''.join(bytes([len(label)]) + label.encode('ascii') for label in name.split('.'))
    question += b'\0' + struct.pack('!HH', 1, 1)
    packet = struct.pack('!HHHHHH', request_id, 0x0100, 1, 0, 0, 0) + question
    address = ipaddress.ip_address(server.split('%', 1)[0])
    family = socket.AF_INET6 if address.version == 6 else socket.AF_INET
    with socket.socket(family, socket.SOCK_DGRAM) as client:
        client.settimeout(timeout)
        if family == socket.AF_INET6:
            _, _, _, scope = socket.getaddrinfo(server, port, family, socket.SOCK_DGRAM,
                                                0, socket.AI_NUMERICHOST)[0][4]
            client.connect((str(address), port, 0, scope))
        else:
            client.connect((str(address), port))
        start = time.monotonic()
        client.send(packet)
        while True:
            client.settimeout(max(0.001, timeout - (time.monotonic() - start)))
            response = client.recv(4096)
            elapsed = time.monotonic() - start
            if elapsed > timeout:
                raise TimeoutError('DNS response deadline exceeded')
            if len(response) < 12:
                continue
            reply_id, flags, questions, answers, _, _ = struct.unpack('!6H', response[:12])
            if reply_id != request_id or not flags & 0x8000:
                continue
            if questions != 1 or response[12:12 + len(question)].lower() != question.lower():
                continue
            if flags & 0x7A0F or not dns_answer_present(response, 12 + len(question), answers):
                raise OSError('DNS returned an error, no answers or a truncated reply')
            return round(elapsed * 1000, 2)


def benchmark_dns(stop, emit, inventory=None):
    inventory = windows.inventory() if inventory is None else inventory
    active = adapter_for_route(inventory)
    servers = dict(PROVIDERS)
    if active and active['dns']:
        servers['current'] = tuple(active['dns'])
    measurements = {}
    for label, addresses in servers.items():
        rows = []
        for address in addresses:
            samples = []
            for name in DNS_NAMES:
                check_cancel(stop)
                try:
                    sample = dns_query(address, name)
                except OSError:
                    sample = None
                samples.append(sample)
            valid = [sample for sample in samples if sample is not None]
            rows.append({'server': address, 'samples_ms': samples,
                         'median_ms': statistics.median(valid) if valid else None,
                         'failures': len(samples) - len(valid)})
            emit('progress', address)
        measurements[label] = rows
    return measurements


def recommendation(measurements):
    current = [row['median_ms'] for row in measurements.get('current', []) if not row['failures']]
    candidates = [
        (row['median_ms'], label, row['server'])
        for label in PROVIDERS for row in measurements.get(label, [])
        if row['failures'] == 0
    ]
    if not current or not candidates:
        return None
    latency, provider, server = min(candidates)
    baseline = min(current)
    if baseline - latency < max(2, baseline * 0.2):
        return None
    return {'provider': provider, 'server': server, 'median_ms': latency, 'baseline_ms': baseline}


def measure_transfer(stop, direction, size, host=SPEED_HOST, connection=http.client.HTTPSConnection):
    route = f'/__down?bytes={size}&r={secrets.token_hex(8)}' if direction == 'download' else '/__up'
    headers = {'Cache-Control': 'no-cache', 'Accept-Encoding': 'identity',
               'User-Agent': 'WOLF-PC-Cleaner/1.5.0'}
    payload = bytes(size) if direction == 'upload' else None
    conn = connection(host, timeout=6)
    try:
        conn.connect()
        check_cancel(stop)
        started = time.monotonic()
        conn.request('GET' if payload is None else 'POST', route, body=payload, headers=headers)
        with conn.getresponse() as response:
            if not 200 <= response.status < 300:
                raise OSError(f'{host}: HTTP {response.status}')
            if direction == 'download':
                transferred = 0
                while transferred < size:
                    check_cancel(stop)
                    if time.monotonic() - started > 12:
                        raise TimeoutError('HTTPS transfer deadline exceeded')
                    chunk = response.read1(min(128 * 1024, size - transferred))
                    if not chunk:
                        break
                    transferred += len(chunk)
                if transferred != size:
                    raise OSError(f'{host}: incomplete download ({transferred}/{size})')
        duration = time.monotonic() - started
        check_cancel(stop)
        return {'bytes': size, 'seconds': duration, 'mbps': size * 8 / duration / 1_000_000}
    finally:
        conn.close()


def throughput(stop, emit, streaming=False):
    directions = ('upload',) if streaming else ('download', 'upload')
    result = {'host': SPEED_HOST}
    for direction in directions:
        try:
            pilot = measure_transfer(stop, direction, MIB)
            seconds = pilot['seconds']
        except (OSError, http.client.HTTPException):
            seconds = 1.4
        cap = 12 * MIB if streaming else 50 * MIB
        target = int(MIB * 1.4 / max(0.01, seconds))
        size = min(cap, max(MIB, target))
        samples = []
        for _ in range(5 if streaming else 3):
            check_cancel(stop)
            try:
                sample = measure_transfer(stop, direction, size)
            except (OSError, http.client.HTTPException) as error:
                samples.append({'error': str(error)})
                emit(direction, None)
            else:
                samples.append(sample)
                emit(direction, sample['mbps'])
            if streaming and stop.wait(1):
                raise Cancelled
        rates = [sample['mbps'] for sample in samples if 'mbps' in sample]
        result[direction] = {
            'samples': samples,
            'median_mbps': statistics.median(rates) if rates else None,
            'min_mbps': min(rates) if rates else None,
            'max_mbps': max(rates) if rates else None,
            'variation_pct': 100 * statistics.pstdev(rates) / statistics.mean(rates) if len(rates) >= 2 else None,
            'failed': len(samples) - len(rates),
        }
    if streaming:
        floor = result['upload']['min_mbps']
        if floor is None or result['upload']['failed']:
            result['budget_kbps'] = None
        else:
            # OBS's 75% starting point, less 160 kbps for audio.
            result['budget_kbps'] = max(0, int(floor * 750) - 160)
    return result


def backup_path():
    return Path(os.environ['LOCALAPPDATA']) / 'PTGamingSK' / 'WOLF PC Cleaner' / 'network-dns.json'


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    output = tempfile.NamedTemporaryFile(dir=path.parent, mode='w', encoding='utf-8',
                                         newline='\n', delete=False)
    temporary = Path(output.name)
    try:
        with output:
            json.dump(data, output, ensure_ascii=False, indent=2, allow_nan=False)
            output.write('\n')
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            temporary.unlink()


def read_backup(path):
    try:
        payload = json.loads(path.read_text(encoding='utf-8'))
        guid = str(uuid.UUID(payload['guid']))
        planned = str(ipaddress.IPv4Address(payload['new_server']))
        if (payload['schema'] != 1 or payload['original_ipv4_mode'] != 'automatic' or
                planned not in {address for group in PROVIDERS.values() for address in group}):
            raise ValueError('Unsupported backup')
    except FileNotFoundError:
        return None
    except (ValueError, TypeError, KeyError) as error:
        raise Notice('bad_backup') from error
    return {**payload, 'guid': guid, 'new_server': planned}


def boost_plan(stop, emit):
    before = diagnose(stop, emit)
    measurements = benchmark_dns(stop, emit, before['inventory'])
    suggestion = recommendation(measurements)
    active = adapter_for_route(before['inventory'])
    eligible = (active and active['hardware'] and active['type_code'] in (6, 71) and
                active['status_code'] == 1 and not before['inventory']['managed'])
    if eligible:
        try:
            eligible = not windows.static_ipv4_dns(active['guid'])
        except (OSError, ValueError, AttributeError):
            eligible = False
    return {'before': before, 'dns': measurements, 'suggestion': suggestion, 'eligible': bool(eligible)}


def create_backup(plan, path):
    original = adapter_for_route(plan['before']['inventory'])
    if not plan['eligible'] or not plan['suggestion'] or original is None:
        raise Notice('no_change')
    if read_backup(path) is not None:
        raise Notice('restore_first')
    inventory = windows.inventory()
    adapter = adapter_for_route(inventory)
    if (inventory['managed'] or not adapter or adapter['guid'] != original['guid'] or
            not adapter['hardware'] or adapter['status_code'] != 1 or
            adapter['dns'] != original['dns'] or windows.static_ipv4_dns(adapter['guid'])):
        raise Notice('network_changed')
    server = plan['suggestion']['server']
    record = {'schema': 1, 'timestamp_utc': utc_now(), 'guid': adapter['guid'],
              'adapter_name': adapter['name'], 'original_ipv4_mode': 'automatic',
              'original_effective_dns': adapter['dns'], 'new_server': server}
    atomic_json(path, record)
    return adapter, record


def after_diagnosis(stop, emit):
    after = diagnose(stop, emit)
    after['dns_comparison'] = benchmark_dns(stop, emit, after['inventory'])
    return after


@contextlib.contextmanager
def backup_lock(path):
    """Serialize recovery actions across app instances without persisting stale locks."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix('.lock').open('a+b') as lock:
        lock.seek(0)
        if os.name == 'nt':
            import msvcrt
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as error:
                raise Notice('backup_busy') from error
        else:
            import fcntl
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise Notice('backup_busy') from error
        yield


def prepare_boost(plan, path):
    with backup_lock(path):
        return create_backup(plan, path)


def apply_boost(plan, stop, emit, path):
    with backup_lock(path):
        adapter, record = create_backup(plan, path)
        server = record['new_server']
        if not windows.change_ipv4_dns(adapter, server):
            path.unlink()
            raise Notice('cancelled')
        if windows.static_ipv4_dns(adapter['guid']) != [server]:
            raise Notice('verify_failed')
    emit('changed', ('applied', record))
    return {'applied': record, 'after': after_diagnosis(stop, emit)}


def recover_dns(path, manual):
    record = read_backup(path)
    if record is None:
        raise Notice('no_backup')
    inventory = windows.inventory()
    adapter = next((a for a in inventory['adapters'] if a['guid'].strip('{}').lower() ==
                    record['guid'] and a['hardware']), None)
    if adapter is None:
        raise Notice('adapter_missing')
    current = windows.static_ipv4_dns(adapter['guid'])
    if current and current != [record['new_server']]:
        raise Notice('network_changed')
    if current and manual:
        raise Notice('manual_restore_pending')
    if current and not windows.change_ipv4_dns(adapter):
        raise Notice('cancelled')
    if windows.static_ipv4_dns(adapter['guid']):
        raise Notice('verify_failed')
    path.unlink()
    return record


def restore_boost(stop, emit, path, manual=False):
    with backup_lock(path):
        record = recover_dns(path, manual)
    emit('changed', ('restored', record))
    return {'restored': record, 'after': after_diagnosis(stop, emit)}


def verify_manual_boost(stop, emit, path):
    record = read_backup(path)
    if record is None:
        raise Notice('no_backup')
    if windows.static_ipv4_dns(record['guid']) != [record['new_server']]:
        raise Notice('manual_apply_pending')
    emit('changed', ('applied', record))
    return {'applied': record, 'after': after_diagnosis(stop, emit)}
