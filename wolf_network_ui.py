"""Tk network dashboard. Workers publish measurements without touching Tk."""
from collections import deque
import ipaddress
import os
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import wolf_network as net
from wolf_network_text import TEXT


BG = '#101214'
PANEL = '#1b1e20'
CONTROL = '#292d30'
GRID = '#363d40'
GREEN = '#53FC18'
FG = '#e8eee8'
MUTED = '#acb5b0'
PAGES = ('boost', 'gaming', 'streaming', 'speed', 'live', 'dns', 'repair', 'adapters')
LANGUAGES = ('Slovenčina', 'Čeština', 'English')


class MeasurementChart(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, height=150, bg=PANEL, highlightthickness=0)
        self.configure(takefocus=False)
        self.series = {}
        self.unit = 'ms'
        self.ceiling = 10
        self.animation = None
        self.bind('<Configure>', lambda event: self.draw())

    def display(self, series, unit):
        self.series = series
        values = [value for data in series.values() for value in data if value is not None]
        self.target_ceiling = max([10, *(value * 1.1 for value in values)])
        self.unit = unit
        if self.animation is None:
            self.animate()

    def animate(self):
        delta = self.target_ceiling - self.ceiling
        if abs(delta) > 0.1:
            self.ceiling += delta * 0.35
            self.animation = self.after(24, self.animate)
        else:
            self.ceiling = self.target_ceiling
            self.animation = None
        self.draw()

    def draw(self):
        self.delete('all')
        left, right = 80, self.winfo_width() - 14
        top, bottom = 16, self.winfo_height() - 25
        if right <= left or bottom <= top:
            return
        for fraction in (0, 0.5, 1):
            y = bottom - (bottom - top) * fraction
            self.create_line(left, y, right, y, fill=GRID)
            self.create_text(left - 7, y, text=f'{self.ceiling * fraction:.1f} {self.unit}',
                             fill=MUTED, anchor='e', font=('Segoe UI', 9))
        colors = (GREEN, '#64c8ff')
        width = max((len(data) for data in self.series.values()), default=2)
        for index, (label, data) in enumerate(self.series.items()):
            color = colors[index % len(colors)]
            self.create_text(left + index * (right - left) / 2, bottom + 15, text=label,
                             fill=color, anchor='w', font=('Segoe UI', 9))
            previous = None
            for sample, value in enumerate(data):
                if value is None:
                    previous = None
                    continue
                x = left + (right - left) * sample / max(1, width - 1)
                y = max(top, bottom - (bottom - top) * value / self.ceiling)
                if previous is not None:
                    self.create_line(*previous, x, y, fill=color, width=2)
                self.create_oval(x - 2, y - 2, x + 2, y + 2, fill=color, outline='')
                previous = x, y

    def destroy(self):
        if self.animation is not None:
            self.after_cancel(self.animation)
        super().destroy()


class NetworkWindow(tk.Toplevel):
    def __init__(self, parent, *, store):
        super().__init__(parent)
        self.parent = parent
        self.store = store
        self.page = 'boost'
        self.events = queue.Queue()
        self.results = {}
        self.samples = {}
        self.target_by_page = {}
        self.measured_targets = {}
        self.operation = None
        self.stop_event = threading.Event()
        self.status_key = None
        self.status_value = None
        self.plan = None
        self.manual_hint = None
        self.change_record = None
        self.backup_file = net.backup_path()
        self.language = tk.StringVar(value=getattr(parent, 'network_language', LANGUAGES[0]))
        self.target = tk.StringVar(value=net.PING_TARGET)
        self.title('WOLF PC Cleaner 1.5.0 | Network Boost')
        self.geometry('1000x670')
        self.minsize(760, 550)
        self.configure(bg=BG)
        self.transient(parent)
        self.grab_set()

        header = tk.Frame(self, bg=BG)
        header.pack(fill='x', padx=22, pady=(16, 12))
        self.label(header, 'NETWORK BOOST UPDATE', size=23, color=GREEN, bold=True).pack(side='left')
        language = ttk.Combobox(header, state='readonly', width=13, values=LANGUAGES,
                                textvariable=self.language)
        language.pack(side='right')
        language.bind('<<ComboboxSelected>>', self.change_language)

        shell = tk.Frame(self, bg=BG)
        shell.pack(fill='both', expand=True, padx=22, pady=(0, 16))
        nav = tk.Frame(shell, bg=PANEL)
        nav.pack(side='left', fill='y', padx=(0, 14))
        self.navigation = {}
        for page in PAGES:
            button = self.button(nav, lambda selected=page: self.select(selected))
            button.pack(fill='x', padx=6, pady=2)
            self.navigation[page] = button

        body = tk.Frame(shell, bg=BG)
        body.pack(side='left', fill='both', expand=True)
        self.title_label = self.label(body, '', size=16, bold=True)
        self.title_label.pack(fill='x')
        self.help_label = self.label(body, '', color=MUTED)
        self.help_label.pack(fill='x', pady=(3, 7))
        self.help_label.bind('<Configure>', lambda event: self.help_label.configure(wraplength=event.width))

        self.actions = tk.Frame(body, bg=BG)
        self.actions.pack(fill='x')
        self.primary = self.button(self.actions, self.start, accent=True)
        self.stop_button = self.button(self.actions, self.cancel)
        self.target_label = self.label(self.actions, '')
        self.target_input = tk.Entry(self.actions, textvariable=self.target, width=17, bg=CONTROL,
                                     fg=FG, insertbackground=FG, relief='flat')
        self.secondary = tk.Frame(body, bg=BG)
        self.secondary.pack(fill='x', pady=(5, 7))
        self.extra_buttons = []
        self.chart_frame = tk.Frame(body, bg=BG)
        self.chart_frame.pack(fill='x', pady=(0, 6))
        self.chart = MeasurementChart(self.chart_frame)
        results = tk.Frame(body, bg=PANEL)
        results.pack(fill='both', expand=True)
        scrollbar = ttk.Scrollbar(results)
        scrollbar.pack(side='right', fill='y')
        self.output = tk.Text(results, bg=PANEL, fg=FG, wrap='word', font=('Segoe UI', 11),
                              relief='flat', padx=12, pady=8, yscrollcommand=scrollbar.set)
        self.output.pack(side='left', fill='both', expand=True)
        scrollbar.configure(command=self.output.yview)

        footer = tk.Frame(body, bg=BG)
        footer.pack(fill='x', pady=(8, 0))
        self.status = self.label(footer, '', color=MUTED)
        self.status.pack(side='left', fill='x', expand=True)
        self.export = self.button(footer, self.export_report)
        self.export.pack(side='right')
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.render()
        self.poll_timer = self.after(80, self.poll)

    def t(self, key, **values):
        return TEXT[key][LANGUAGES.index(self.language.get())].format(**values)

    def label(self, parent, text, size=10, color=FG, bold=False):
        return tk.Label(parent, text=text, bg=BG, fg=color, anchor='w', justify='left',
                        font=('Segoe UI', size, 'bold' if bold else 'normal'))

    def button(self, parent, command, accent=False):
        return tk.Button(parent, command=command, bg=GREEN if accent else CONTROL,
                         fg=BG if accent else FG, activebackground='#80ff55' if accent else GRID,
                         activeforeground=BG if accent else FG, disabledforeground='#7c8582',
                         relief='flat', font=('Segoe UI', 10), padx=9, pady=5)

    def change_language(self, _event=None):
        self.parent.network_language = self.language.get()
        self.render()

    def select(self, page):
        if self.page in ('gaming', 'live'):
            self.target_by_page[self.page] = self.target.get()
        self.page = page
        self.target.set(self.target_by_page.get(page, net.PING_TARGET))
        self.render()

    def render(self):
        for page, button in self.navigation.items():
            button.configure(text=self.t(page), anchor='w',
                             fg=GREEN if page == self.page else FG)
        self.title_label.configure(text=self.t(self.page))
        self.help_label.configure(text=self.t(self.page + '_help'))
        status = self.t(self.status_key) if self.status_key else ''
        if self.status_value:
            status += '  ' + self.status_value
        self.status.configure(text=status[:85])
        self.primary.configure(text=self.t('refresh' if self.page == 'adapters' else 'run'),
                               state='disabled' if self.operation else 'normal')
        self.stop_button.configure(text=self.t('stop'), state='normal'
                                   if self.operation and not self.operation[2] else 'disabled')
        self.export.configure(text=self.t('export'))
        for widget in (self.primary, self.stop_button, self.target_label, self.target_input):
            widget.pack_forget()
        self.primary.pack(side='left')
        self.stop_button.pack(side='left', padx=(6, 10))
        if self.page in ('gaming', 'live'):
            self.target_label.configure(text=self.t('target'))
            self.target_label.pack(side='left', padx=(3, 8))
            self.target_input.pack(side='left', ipady=4)
        for button in self.extra_buttons:
            button.destroy()
        self.extra_buttons.clear()
        if self.page == 'boost':
            self.extra('apply', self.confirm_apply, self.plan and self.plan['eligible']
                       and self.plan['suggestion'] and not self.backup_file.exists())
            self.extra('restore', self.confirm_restore)
            if self.store:
                self.extra('verify_apply', lambda: self.begin(
                    'boost', lambda s, e: net.verify_manual_boost(s, e, self.backup_file)))
                self.extra('verify_restore', lambda: self.begin(
                    'boost', lambda s, e: net.restore_boost(s, e, self.backup_file, manual=True), True))
        if self.page == 'repair':
            if not self.store:
                self.extra('flush', self.confirm_flush)
            self.extra('settings', lambda: self.open_settings('ms-settings:network-status'))
            self.extra('troubleshoot', lambda: self.open_settings('ms-settings:troubleshoot'))
        self.render_data()

    def extra(self, key, command, enabled=True):
        button = self.button(self.secondary, command)
        button.configure(text=self.t(key), state='normal' if enabled and not self.operation else 'disabled')
        index = len(self.extra_buttons)
        button.grid(row=index // 2, column=index % 2, sticky='w', padx=(0, 5), pady=2)
        self.extra_buttons.append(button)

    def render_data(self):
        data = self.samples.get(self.page, {})
        if self.page in ('boost', 'gaming', 'streaming', 'speed', 'live', 'repair'):
            self.chart.pack(fill='x')
            if 'ping' in data:
                names = {'ping': 'ICMP'}
                unit = 'ms'
            else:
                names = {key: self.t(key) for key in ('download', 'upload')}
                unit = 'Mb/s'
            self.chart.display({label: list(data[key]) for key, label in names.items() if key in data}, unit)
        else:
            self.chart.pack_forget()
        self.output.configure(state='normal')
        self.output.delete('1.0', 'end')
        self.output.insert('end', self.output_text())
        self.output.configure(state='disabled')

    def begin(self, page, function, mutation=False, *, reset=True):
        if self.operation:
            return
        self.operation = page, function, mutation
        self.stop_event = stop = threading.Event()
        self.status_key = 'working_change' if mutation else 'working'
        self.status_value = None
        if reset:
            self.samples[page] = {}
        self.render()

        def emit(kind, value):
            self.events.put((kind, value))

        def worker():
            try:
                emit('result', function(stop, emit))
            except net.Cancelled:
                emit('notice', 'cancelled')
            except net.Notice as error:
                emit('notice', str(error))
            except Exception as error:
                emit('error', str(error) or type(error).__name__)

        threading.Thread(target=worker, daemon=True).start()

    def start(self):
        page = self.page
        target = net.PING_TARGET
        if page in ('gaming', 'live'):
            try:
                target = str(ipaddress.IPv4Address(self.target.get().strip()))
            except ValueError:
                messagebox.showerror(self.t('error'), self.t('invalid_target'), parent=self)
                return
            self.target_by_page[page] = target
            self.measured_targets[page] = target
        if page == 'boost':
            self.plan = None
            self.manual_hint = None
        jobs = {
            'boost': net.boost_plan,
            'gaming': lambda s, e: net.measure_ping(s, e, 30, target),
            'streaming': lambda s, e: net.throughput(s, e, streaming=True),
            'speed': net.throughput,
            'live': lambda s, e: net.stream_ping(s, e, target),
            'dns': net.benchmark_dns,
            'repair': net.diagnose,
            'adapters': lambda s, e: net.windows.inventory(),
        }
        self.begin(page, jobs[page])

    def cancel(self):
        if self.operation and not self.operation[2]:
            self.stop_event.set()
            self.status_key = 'stopping'
            self.status_value = None
            self.render()

    def close(self):
        if self.operation and self.operation[2]:
            messagebox.showinfo(self.title(), self.t('working_change'), parent=self)
            return
        self.stop_event.set()
        self.after_cancel(self.poll_timer)
        self.parent.netwin = None
        self.destroy()

    def confirm_apply(self):
        adapter = net.adapter_for_route(self.plan['before']['inventory'])
        server = self.plan['suggestion']['server']
        if not messagebox.askyesno(self.t('apply'), self.t('apply_confirm', adapter=adapter['name'],
                                                          server=server), parent=self):
            return
        plan = self.plan
        if self.store:
            self.begin('boost', lambda s, e: {'manual': net.prepare_boost(plan, self.backup_file)[1]}, True, reset=False)
        else:
            self.begin('boost', lambda s, e: net.apply_boost(plan, s, e, self.backup_file), True, reset=False)

    def confirm_restore(self):
        if not self.backup_file.exists():
            messagebox.showinfo(self.t('restore'), self.t('no_backup'), parent=self)
        elif messagebox.askyesno(self.t('restore'), self.t('restore_confirm'), parent=self):
            if self.store:
                messagebox.showinfo(self.t('restore'), self.t('manual_restore'), parent=self)
                self.open_settings('ms-settings:network-status')
            else:
                self.begin('boost', lambda s, e: net.restore_boost(s, e, self.backup_file), True, reset=False)

    def confirm_flush(self):
        if not messagebox.askyesno(self.t('flush'), self.t('flush_confirm'), parent=self):
            return

        def repair(stop, emit):
            before = net.diagnose(stop, emit)
            if not net.windows.run_admin('ipconfig.exe', '/flushdns'):
                raise net.Notice('cancelled')
            return {'before': before, 'after': net.diagnose(stop, emit)}

        self.begin('repair', repair, True)

    def open_settings(self, uri):
        try:
            os.startfile(uri)
        except (OSError, AttributeError) as error:
            messagebox.showerror(self.t('error'), str(error), parent=self)

    def poll(self):
        while True:
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            page = self.operation[0]
            if kind in ('ping', 'download', 'upload'):
                self.samples[page].setdefault(kind, deque(maxlen=60)).append(value)
                if page == self.page:
                    self.render_data()
            elif kind == 'changed':
                self.change_record = value
                self.results.setdefault('boost', {})['last_verified_change'] = dict([value])
            elif kind == 'progress':
                if self.status_key != 'stopping':
                    self.status_value = value
                    self.status.configure(text=self.t(self.status_key) + '  ' + value)
            else:
                self.finish(page, kind, value)
        self.poll_timer = self.after(80, self.poll)

    def finish(self, page, kind, value):
        self.operation = None
        self.status_value = None
        self.status_key = 'done'
        if kind == 'notice':
            self.status_key = value
            if value != 'cancelled':
                messagebox.showinfo(self.t('error'), self.t(value), parent=self)
        elif kind == 'error':
            self.status_key = 'error'
            messagebox.showerror(self.t('error'), value, parent=self)
        elif page == 'boost' and 'manual' in value:
            record = value['manual']
            self.manual_hint = record
            messagebox.showinfo(self.t('apply'), self.t('manual_apply', adapter=record['adapter_name'],
                                                      server=record['new_server']), parent=self)
            self.open_settings('ms-settings:network-status')
        elif page == 'boost':
            if 'suggestion' in value:
                self.plan = value
                self.results.setdefault('boost', {})['analysis'] = value
            else:
                self.results.setdefault('boost', {}).setdefault('changes', []).append(value)
                self.plan = None
                self.manual_hint = None
        else:
            self.results[page] = value
        self.render()

    def units(self, value, unit):
        return self.t('unavailable') if value is None else f'{value:.1f} {unit}'

    def ping_text(self, result):
        return self.t('ping_metrics', **{key: result[key] for key in ('target', 'sent', 'received')},
                      loss=self.units(result['loss_pct'], '%'),
                      avg=self.units(result['average_ms'], 'ms'),
                      jitter=self.units(result['jitter_ms'], 'ms'))

    def diagnosis_text(self, result):
        active = net.adapter_for_route(result['inventory'])
        return '\n'.join((
            self.ping_text(result['icmp']),
            f"TCP {net.PING_TARGET}:443 • {self.units(result['tcp_ms'], 'ms')}",
            f"{self.t('dns_system')} • {self.t('yes' if result['system_dns'] else 'no')}",
            f"{self.t('active')} • {active['name'] if active else self.t('unavailable')}",
        ))

    def dns_text(self, result):
        return '\n'.join(
            self.t('dns_row', name=self.t('dns_current') if label == 'current' else label,
                   ip=row['server'], median=self.units(row['median_ms'], 'ms'),
                   bad=row['failures'], total=len(row['samples_ms']))
            for label, rows in result.items() for row in rows
        )

    def rates_text(self, result):
        lines = []
        for direction in ('download', 'upload'):
            if direction not in result:
                continue
            data = result[direction]
            lines.append(self.t('rate', direction=self.t(direction),
                                median=self.units(data['median_mbps'], 'Mb/s'),
                                minimum=self.units(data['min_mbps'], 'Mb/s'),
                                maximum=self.units(data['max_mbps'], 'Mb/s'),
                                variation=self.units(data['variation_pct'], '%'), failed=data['failed']))
        return '\n'.join(lines)

    def stream_text(self, result):
        rates = self.rates_text(result)
        budget = result['budget_kbps']
        if budget is None:
            return f"{rates}\n\n{self.t('stream_insufficient')}\n{self.t('stream_route')}"
        lines = [rates, '', self.t('stream_budget', budget=budget), '']
        profiles = [
            ('YouTube', ((17000, '1080p60'), (8000, '720p60'))),
            ('Kick', ((8000, '1080p60'), (5000, '720p60'))),
            ('Twitch', ((6000, '1080p60'), (4500, '720p60'))),
        ]
        for platform, options in profiles:
            selected = next((f'{profile}  ·  {rate} kb/s' for rate, profile in options if rate <= budget),
                            self.t('stream_lower'))
            lines.append(f'{platform}  •  {selected}')
        lines.extend(('', self.t('stream_route')))
        return '\n'.join(lines)

    def boost_text(self, result):
        lines = []
        analysis = result.get('analysis')
        if analysis:
            lines.extend((self.t('before'), self.diagnosis_text(analysis['before']), ''))
            suggestion = analysis['suggestion']
            if suggestion:
                lines.append(self.t('recommend', provider=suggestion['provider'], server=suggestion['server'],
                                    new=self.units(suggestion['median_ms'], 'ms'),
                                    old=self.units(suggestion['baseline_ms'], 'ms')))
            else:
                lines.append(self.t('no_change'))
            if not analysis['eligible']:
                lines.append(self.t('ineligible'))
            lines.extend(('', self.dns_text(analysis['dns'])))
        if self.manual_hint:
            lines.extend(('', self.t('manual_apply', adapter=self.manual_hint['adapter_name'],
                                     server=self.manual_hint['new_server'])))
        if self.change_record:
            kind, _record = self.change_record
            lines.extend(('', self.t('change_' + kind)))
        if result.get('changes'):
            after = result['changes'][-1]['after']
            lines.extend(('', self.t('after'), self.diagnosis_text(after), '',
                          self.dns_text(after['dns_comparison'])))
        return '\n'.join(lines) or self.t('no_data')

    def adapter_text(self, inventory):
        lines = []
        adapters = sorted(inventory['adapters'], key=lambda a: (a['index'] != inventory['active'], a['name']))
        for adapter in adapters:
            kind = {6: 'Ethernet', 71: 'Wi-Fi', 243: 'WWAN', 244: 'WWAN'}.get(
                adapter['type_code'], self.t('other'))
            if not adapter['hardware']:
                kind = self.t('virtual')
            state = self.t('connected' if adapter['status_code'] == 1 else 'disconnected')
            active = '  •  ' + self.t('active') if adapter['index'] == inventory['active'] else ''
            speeds = '  /  '.join(self.units(value / 1_000_000 if value > 0 else None, 'Mb/s')
                                  for value in (adapter['receive_bps'], adapter['transmit_bps']))
            lines.extend((
                f"{adapter['name']}  •  {kind}  •  {state}{active}", adapter['description'],
                f"{self.t('link')} ↓ / ↑  •  {speeds}",
                'DNS  •  ' + (', '.join(adapter['dns']) or self.t('unavailable')), '',
            ))
        return '\n'.join(lines) if lines else self.t('no_data')

    def output_text(self):
        result = self.results.get(self.page)
        if self.page == 'live':
            points = list(self.samples.get('live', {}).get('ping', ()))
            if points:
                return self.ping_text({'target': self.measured_targets['live'], **net.ping_summary(points)})
        if self.page == 'boost':
            return self.boost_text(result or {})
        if result is None:
            return self.t('no_data')
        if self.page == 'gaming':
            return self.ping_text(result) + '\n\n' + self.t('icmp_note')
        if self.page == 'speed':
            return self.rates_text(result) + '\n\n' + self.t('speed_note')
        if self.page == 'streaming':
            return self.stream_text(result)
        if self.page == 'dns':
            return self.dns_text(result)
        if self.page == 'adapters':
            return self.adapter_text(result)
        if self.page == 'repair':
            if 'after' in result:
                return f"{self.t('before')}\n{self.diagnosis_text(result['before'])}\n\n" \
                       f"{self.t('after')}\n{self.diagnosis_text(result['after'])}"
            return self.diagnosis_text(result) + '\n\n' + self.t('icmp_note') + '\n' + self.t('repair_tip')
        return self.t('no_data')

    def export_report(self):
        file = filedialog.asksaveasfilename(
            parent=self, title=self.t('export'), defaultextension='.json',
            initialfile='WOLF-Network-1.5.0.json', filetypes=[('JSON', '*.json')],
        )
        if not file:
            return
        samples = {page: {kind: list(values) for kind, values in data.items()}
                   for page, data in self.samples.items()}
        report = {'schema': 1, 'app_version': '1.5.0', 'timestamp_utc': net.utc_now(),
                  'results': self.results, 'recent_samples': samples,
                  'sample_targets': self.measured_targets}
        try:
            net.atomic_json(Path(file), report)
        except (OSError, ValueError) as error:
            messagebox.showerror(self.t('error'), str(error), parent=self)
        else:
            messagebox.showinfo(self.t('export'), self.t('saved'), parent=self)
