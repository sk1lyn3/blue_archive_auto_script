import json
import os
import re
import sys
from core.config.generated_user_config import Config
from core.config.shop import SHOP_CONFIG_SPECS, migrate_shop_selection
from core.config.generated_static_config import StaticConfig
from dataclasses import asdict, fields
from core.atomic_io import write_json


class ConfigSet:
    static_config: StaticConfig = None

    def __init__(self, config_dir, translator=None):
        # change happens in self.config ( dataclass )
        # save change : dataclass --> dict --> json_str
        super().__init__()
        self._translator = translator
        if ConfigSet.static_config is None:
            ConfigSet._init_static_config()
        self.config: Config
        self.config_dir = None
        if os.path.exists(f'config/{config_dir}/config.json'):  # relative path
            self.config_dir = os.path.abspath(f'config/{config_dir}')
        elif os.path.exists(f'{config_dir}/config.json'):  # absolute path
            self.config_dir = config_dir
        else:
            raise FileNotFoundError(f'config/{config_dir}/config.json not found')
        # AIO profiles have their own manifest. Desktop clients own their confirmation flow.
        self._aio_profile = os.path.isfile(os.path.join(self.config_dir, "profile.json"))
        self.server_mode = "CN"
        self._init_config()
        self.inject_comp_list = []
        self.inject_config_list = []
        self.window = None
        self.main_thread = None
        self.signals = {}

    @staticmethod
    def _init_static_config():
        with open('config/static.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
            ConfigSet.static_config = StaticConfig(**data)

    def _load_config(self):
        from core.config.default_config import DEFAULT_CONFIG
        with open(os.path.join(self.config_dir, "config.json"), 'r', encoding='utf-8') as f:
            raw = json.load(f)
        # Old APK profiles can lack new fields or carry client-specific keys.
        values = {**json.loads(DEFAULT_CONFIG), **raw}
        return Config(**{f.name: values[f.name] for f in fields(Config) if f.name in values}), raw

    def read_snapshot(self) -> Config:
        """Read one file version without changing the running profile or writing to disk."""
        return self._load_config()[0]

    def _init_config(self):
        self.config, raw = self._load_config()
        self.server_mode = self.get_server_mode(self.config.server)
        if self._aio_profile:
            self._migrate_shops(raw)

    def _migrate_shops(self, raw):
        changed = False
        for key, snapshot, price_key in SHOP_CONFIG_SPECS:
            current = getattr(self.static_config, price_key).get(self.server_mode)
            if not current:
                continue
            selected = getattr(self.config, key)
            previous = getattr(self.config, snapshot)
            if previous == current and isinstance(selected, list) and len(selected) == len(current) and all(
                    type(bit) in (int, float) and bit in (0, 1) for bit in selected):
                continue
            raw[key] = migrate_shop_selection(selected, previous, current)
            raw[snapshot] = current
            setattr(self.config, key, raw[key])
            setattr(self.config, snapshot, current)
            changed = True
        if changed:
            write_json(os.path.join(self.config_dir, "config.json"), raw, indent=4)

    @staticmethod
    def get_server_mode(server):
        if server in ['官服', 'B服']:
            return 'CN'
        if server in ['国际服', '国际服青少年', '韩国ONE', 'Steam国际服']:
            return 'Global'
        if server in ['日服', '日服PC端']:
            return 'JP'

    def _get_translator(self):
        if self._translator is not None:
            return self._translator
        module = sys.modules.get("gui.util.translator")
        return getattr(module, "baasTranslator", None)

    def get(self, key, default=None):
        self._init_config()
        value = getattr(self.config, key, default)
        translator = self._get_translator()
        return translator.tr('ConfigTranslation', value) if translator is not None else value

    def has(self, key):
        self._init_config()
        return hasattr(self.config, key)

    def set(self, key, value):
        self._init_config()
        translator = self._get_translator()
        if translator is not None:
            value = translator.undo(value)
        setattr(self.config, key, value)
        self.save()
        self.dynamic_update(key)

    def update(self, key, value):
        self.set(key, value)

    def save(self):
        data = asdict(self.config)
        write_json(os.path.join(self.config_dir, "config.json"), data, indent=4)

    def dynamic_update(self, key):
        if key not in self.inject_config_list: return
        for comp in self.inject_comp_list:
            comp.config_updated(key)

    def __getitem__(self, item: str):
        return self.get(item)

    def add_signal(self, key, signal):
        self.signals[key] = signal

    def get_signal(self, key):
        return self.signals.get(key)

    def get_signals(self):
        return self.signals

    def set_window(self, window):
        self.window = window

    def get_window(self):
        return self.window

    def set_main_thread(self, thread):
        self.main_thread = thread

    def get_main_thread(self):
        return self.main_thread

    def inject(self, component, string_rule, attribute="setText"):
        """
        Inject a component with a string rule
        :param component: Component to inject
        :param string_rule: String rule
        :param attribute: Attribute to inject (default is setText)
        :return: BoundComponent, which can be ignored
        """
        from gui.util.customized_ui import BoundComponent
        bounded = BoundComponent(component, string_rule, self, attribute)
        self.inject_config_list.extend(re.findall(r'{(.*?)}', string_rule))
        self.inject_comp_list.append(bounded)
        return bounded

    def update_create_quantity_entry(self):
        dft = self.static_config.create_item_order[self.server_mode]["basic"]
        dft_list = [item for sublist in dft.values() for item in sublist]
        pop_list = []
        for key in self.config.create_item_holding_quantity:
            if key not in dft_list:
                pop_list.append(key)
        for key in pop_list:
            self.config.create_item_holding_quantity.pop(key)

        for entry in dft_list:
            if entry not in self.config.create_item_holding_quantity:
                self.config.create_item_holding_quantity[entry] = -1
        self.save()
