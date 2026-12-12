import os
from pathlib import Path
from socketserver import BaseRequestHandler, UDPServer
import struct
import tempfile
import threading
import unittest
from unittest.mock import patch
from string import Formatter

import wolf_network as network
from wolf_network_text import TEXT


class DnsHandler(BaseRequestHandler):
    def handle(self):
        query, sender = self.request
        header = query[:2] + struct.pack('!5H', 0x8180, 1, 1, 0, 0)
        answer = struct.pack('!HHHIH4B', 0xc00c, 1, 1, 60, 4, 192, 0, 2, 1)
        sender.sendto(header + query[12:] + answer, self.client_address)


class NetworkTests(unittest.TestCase):
    def test_dns_udp_round_trip(self):
        with UDPServer(('127.0.0.1', 0), DnsHandler) as server:
            thread = threading.Thread(target=server.handle_request)
            thread.start()
            try:
                self.assertGreaterEqual(network.dns_query('127.0.0.1', 'example.com',
                                                          port=server.server_address[1]), 0)
            finally:
                thread.join(2)

    def test_dns_discards_truncated_and_non_a_answers(self):
        self.assertFalse(network.dns_answer_present(b'\xc0', 0, 1))
        aaaa = struct.pack('!HHHIH', 0xc00c, 28, 1, 60, 16) + bytes(16)
        self.assertFalse(network.dns_answer_present(aaaa, 0, 1))

    def test_jitter_ignores_gaps(self):
        data = network.ping_summary([10, 14, None, 35, 29])
        self.assertAlmostEqual(data['loss_pct'], 20)
        self.assertEqual(data['jitter_ms'], 5)
        self.assertIsNone(network.ping_summary([1, None, 8])['jitter_ms'])

    def test_recommendation_requires_reliable_improvement(self):
        current = {'median_ms': 20, 'failures': 0, 'server': '192.0.2.1'}
        test = {'median_ms': 11, 'failures': 1, 'server': '1.1.1.1'}
        self.assertIsNone(network.recommendation({'current': [current], 'Cloudflare': [test]}))
        test['failures'] = 0
        self.assertEqual(network.recommendation({'current': [current], 'Cloudflare': [test]})['server'],
                         '1.1.1.1')
        test['median_ms'] = 19
        self.assertIsNone(network.recommendation({'current': [current], 'Cloudflare': [test]}))

    def test_stream_budget_requires_all_samples(self):
        sample = {'bytes': 1000, 'seconds': 1, 'mbps': 12}
        with patch.object(network, 'measure_transfer', return_value=sample), \
                patch.object(threading.Event, 'wait', return_value=False):
            result = network.throughput(threading.Event(), lambda *args: None, streaming=True)
            self.assertEqual(result['budget_kbps'], 8840)
            self.assertEqual(result['upload']['variation_pct'], 0)
        with patch.object(network, 'measure_transfer', side_effect=[sample, TimeoutError(), *[sample] * 4]), \
                patch.object(threading.Event, 'wait', return_value=False):
            result = network.throughput(threading.Event(), lambda *args: None, streaming=True)
            self.assertIsNone(result['budget_kbps'])
            self.assertEqual(result['upload']['failed'], 1)

    def test_backup_survives_failed_mutation_and_restores(self):
        adapter = {'guid': '{91DC05D3-4B01-4A11-9B2A-4612AD87B934}', 'index': 15, 'name': 'Lab',
                   'hardware': True, 'status_code': 1, 'dns': ['192.0.2.1']}
        inventory = {'active': 15, 'adapters': [adapter], 'managed': False}
        plan = {'before': {'inventory': inventory}, 'eligible': True,
                'suggestion': {'server': '1.1.1.1'}}
        stop = threading.Event()
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(network.windows, 'inventory', return_value=inventory), \
                patch.object(network.windows, 'static_ipv4_dns') as static, \
                patch.object(network.windows, 'change_ipv4_dns') as change, \
                patch.object(network, 'after_diagnosis', return_value={}):
            path = Path(tmp) / 'backup.json'
            static.return_value = []
            change.side_effect = OSError('Windows rejected operation')
            with self.assertRaises(OSError):
                network.apply_boost(plan, stop, lambda *args: None, path)
            self.assertEqual(network.read_backup(path)['original_ipv4_mode'], 'automatic')
            static.return_value = ['8.8.8.8']
            with self.assertRaisesRegex(network.Notice, 'network_changed'):
                network.restore_boost(stop, lambda *args: None, path)
            self.assertTrue(path.exists())
            static.side_effect = [['1.1.1.1'], []]
            change.side_effect = None
            change.return_value = True
            network.restore_boost(stop, lambda *args: None, path)
            self.assertFalse(path.exists())
            change.assert_called_with(adapter)

    def test_backup_lock_rejects_overlapping_operations(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'backup.json'
            with network.backup_lock(path), self.assertRaisesRegex(network.Notice, 'backup_busy'):
                with network.backup_lock(path):
                    self.fail('Second writer acquired the lock')

    def test_report_utf8_and_no_temporary_files(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'report.json'
            network.atomic_json(path, {'adapter': 'Sieť'})
            self.assertIn('Sieť', path.read_text(encoding='utf-8'))
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_translation_parameters_match(self):
        for key, strings in TEXT.items():
            with self.subTest(key=key):
                fields = [{field for _, field, _, _ in Formatter().parse(text) if field}
                          for text in strings]
                self.assertEqual(len(fields), 3)
                self.assertTrue(all(field_set == fields[0] for field_set in fields))


@unittest.skipUnless(os.name == 'nt', 'Windows runtime required')
class WindowsReadOnlyTests(unittest.TestCase):
    def test_native_icmp_loopback(self):
        self.assertIsNotNone(network.windows.ping('127.0.0.1'))

    def test_network_inventory_from_windows(self):
        inventory = network.windows.inventory()
        self.assertTrue(inventory['adapters'])
        self.assertIsInstance(inventory['managed'], bool)
        for adapter in inventory['adapters']:
            self.assertIsInstance(adapter['dns'], list)
            self.assertGreater(adapter['index'], 0)
        active = network.adapter_for_route(inventory)
        if active and active['hardware']:
            self.assertIsInstance(network.windows.static_ipv4_dns(active['guid']), list)

    def test_public_https_download_and_upload(self):
        import socket

        stop = threading.Event()
        for direction in ('download', 'upload'):
            with self.subTest(direction=direction):
                try:
                    result = network.measure_transfer(stop, direction, 256 * 1024)
                except (socket.gaierror, TimeoutError, ConnectionError) as error:
                    self.skipTest(f'The runner could not reach the Cloudflare endpoint: {error}')
                self.assertEqual(result['bytes'], 256 * 1024)
                self.assertGreater(result['mbps'], 0)

    def test_public_resolvers(self):
        for provider, servers in network.PROVIDERS.items():
            with self.subTest(provider=provider):
                try:
                    result = network.dns_query(servers[0], 'www.ietf.org')
                except (TimeoutError, ConnectionError) as error:
                    self.skipTest(f'The runner could not reach {provider} on UDP/53: {error}')
                self.assertGreaterEqual(result, 0)

    def test_dashboard_opens_in_three_languages(self):
        import tkinter as tk
        from wolf_network_ui import LANGUAGES, NetworkWindow, PAGES

        root = tk.Tk()
        root.withdraw()
        try:
            for store in (False, True):
                window = NetworkWindow(root, store=store)
                root.update()
                for language in LANGUAGES:
                    window.language.set(language)
                    for page in PAGES:
                        window.select(page)
                        root.update_idletasks()
                        self.assertEqual(window.title_label.cget('text'), window.t(page))
                window.close()
        finally:
            root.destroy()
