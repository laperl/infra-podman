"""LiteLLM (R66, docs/services/litellm.md): the filters of plugins/filter/litellm.py and the
patterns of personal data in roles/litellm/defaults/main.yml.

The examples are those of section 5 of its page, with fictitious names.
"""
from __future__ import annotations

import copy
import importlib.util
import re
import unittest
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("litellm_filters", REPO / "plugins/filter/litellm.py")
ll = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ll)
DEFAULTS = yaml.safe_load((REPO / "roles/litellm/defaults/main.yml").read_text())

SERVERS = [
    {"name": "vllm-qwen", "host": "172.17.0.1", "port": 8001, "secret": "vllm-qwen-api-key"},
    {"name": "stt", "host": "172.17.0.1", "port": 8090, "secret": "stt-api-key"},
]
GUARDRAILS = {"personal-data": {"guardrail": "litellm_content_filter", "mode": "pre_call", "default_on": True,
                                "patterns": []}}
LOCAL = {
    "name": "servidor",
    "networking": {"inbound": {"publish": ["127.0.0.1:18130:4000"]}, "egress": ["172.17.0.1/32"]},
    "models": [
        {"model_name": "qwen-fast", "server": "vllm-qwen",
         "litellm_params": {"model": "hosted_vllm//models/Qwen/x", "max_tokens": 400,
                            "extra_body": {"chat_template_kwargs": {"enable_thinking": False}}},
         "model_info": {"mode": "chat"}},
        {"model_name": "whisper-1", "server": "stt", "litellm_params": {"model": "openai/whisper-1"},
         "model_info": {"mode": "audio_transcription"}},
    ],
}
EXTERNAL = {
    "name": "servidorext",
    "networking": {"inbound": {"publish": ["127.0.0.1:18131:4000"]}, "egress": True},
    "keys": {"OPENROUTER_API_KEY": "litellm-servidorext-openrouter-key"},
    "guardrails": ["personal-data"],
    "models": [{"model_name": "ext-deepseek-r1", "key": "OPENROUTER_API_KEY",
                "litellm_params": {"model": "openrouter/deepseek/deepseek-r1"}}],
}


def problems(item, servers=SERVERS):
    return ll.litellm_problems(item, servers, GUARDRAILS)


def changed(base, **changes):
    item = copy.deepcopy(base)
    item.update(changes)
    return item


class Problems(unittest.TestCase):
    def test_the_examples_of_the_page_are_fine(self):
        self.assertEqual(problems(LOCAL), [])
        self.assertEqual(problems(EXTERNAL), [])

    def test_never_api_base_or_api_key_in_the_inventory(self):
        item = copy.deepcopy(LOCAL)
        item["models"][0]["litellm_params"]["api_key"] = "sk-fictitious"
        self.assertTrue(any("never api_key" in p for p in problems(item)))

    def test_a_model_says_server_or_key_not_both(self):
        item = copy.deepcopy(LOCAL)
        item["models"][0]["key"] = "X_API_KEY"
        self.assertTrue(any("exactly one of server" in p for p in problems(item)))

    def test_an_unknown_server_is_refused(self):
        item = copy.deepcopy(LOCAL)
        item["models"][0]["server"] = "comfyui"
        self.assertTrue(any("not in litellm_model_servers" in p for p in problems(item)))

    def test_a_local_instance_has_no_ext_models_and_no_way_out_to_everything(self):
        item = copy.deepcopy(LOCAL)
        item["models"][0]["model_name"] = "ext-qwen"
        self.assertTrue(any("this instance is local" in p for p in problems(item)))
        item = changed(LOCAL, networking={"inbound": {"publish": ["127.0.0.1:18130:4000"]}, "egress": True})
        self.assertTrue(any("cannot have egress: true" in p for p in problems(item)))
        item = changed(LOCAL, networking={"inbound": {"publish": ["127.0.0.1:18130:4000"]}})
        self.assertTrue(any("networking.egress is required" in p for p in problems(item)))

    def test_the_way_out_of_a_local_instance_covers_its_model_servers(self):
        item = changed(LOCAL, networking={"inbound": {"publish": ["127.0.0.1:18130:4000"]}, "egress": ["192.168.1.20"]})
        self.assertTrue(any("is not in networking.egress" in p for p in problems(item)))

    def test_an_external_instance_only_has_ext_models_with_keys(self):
        item = copy.deepcopy(EXTERNAL)
        item["models"][0]["model_name"] = "deepseek-r1"
        self.assertTrue(any("every model is called ext-" in p for p in problems(item)))
        item = copy.deepcopy(EXTERNAL)
        item["models"].append({"model_name": "ext-qwen", "server": "vllm-qwen", "litellm_params": {"model": "x"}})
        self.assertTrue(any("only has external models" in p for p in problems(item)))
        item = copy.deepcopy(EXTERNAL)
        item["models"][0]["key"] = "ANTHROPIC_API_KEY"
        self.assertTrue(any("not in keys:" in p for p in problems(item)))

    def test_keys_cannot_take_the_names_of_litellm(self):
        item = changed(EXTERNAL, keys={"LITELLM_MASTER_KEY": "x"})
        self.assertTrue(any("not LITELLM_" in p for p in problems(item)))

    def test_what_security_needs_cannot_be_overridden(self):
        for section, key in (("general_settings_extra", "master_key"), ("litellm_settings_extra", "turn_off_message_logging"),
                             ("general_settings_extra", "trusted_proxy_ranges"), ("litellm_settings_extra", "json_logs")):
            with self.subTest(key=key):
                self.assertTrue(any("the role fixes it" in p for p in problems(changed(LOCAL, **{section: {key: "x"}}))))

    def test_unknown_keys_guardrails_and_settings_are_refused(self):
        self.assertTrue(any("unknown key" in p for p in problems(changed(LOCAL, colour="red"))))
        self.assertTrue(any("guardrails: unknown" in p for p in problems(changed(LOCAL, guardrails=["presidio"]))))
        self.assertTrue(any("log_level" in p for p in problems(changed(LOCAL, log_level="TRACE"))))
        self.assertTrue(any("request_timeout" in p for p in problems(changed(LOCAL, request_timeout=0))))

    def test_model_servers_are_checked(self):
        bad = [{"name": "vLLM", "host": "docker0", "port": 0, "secret": "Key"}]
        found = ll.server_problems(bad)
        for words in ("name", "host", "port", "secret"):
            self.assertTrue(any(f": {words}" in p for p in found), words)
        self.assertTrue(any("repeated name" in p for p in ll.server_problems(SERVERS + SERVERS[:1])))


class Config(unittest.TestCase):
    def test_the_role_writes_api_base_and_api_key(self):
        config = ll.litellm_config(LOCAL, SERVERS, GUARDRAILS, 600, True)
        first = config["model_list"][0]["litellm_params"]
        self.assertEqual(first["api_base"], "http://172.17.0.1:8001/v1")
        self.assertEqual(first["api_key"], "os.environ/LITELLM_SERVER_VLLM_QWEN_KEY")
        self.assertEqual(first["extra_body"], {"chat_template_kwargs": {"enable_thinking": False}})
        external = ll.litellm_config(EXTERNAL, SERVERS, GUARDRAILS, 600, True)
        self.assertEqual(external["model_list"][0]["litellm_params"],
                         {"model": "openrouter/deepseek/deepseek-r1", "api_key": "os.environ/OPENROUTER_API_KEY"})

    def test_what_the_role_fixes(self):
        config = ll.litellm_config(changed(LOCAL, litellm_settings_extra={"callbacks": ["otel"], "drop_params": True}),
                                   SERVERS, GUARDRAILS, 600, True)
        self.assertEqual(config["general_settings"], {"master_key": "os.environ/LITELLM_MASTER_KEY", "trusted_proxy_ranges": []})
        settings = config["litellm_settings"]
        self.assertIs(settings["turn_off_message_logging"], True)
        self.assertIs(settings["json_logs"], True)
        self.assertEqual(settings["callbacks"], ["otel", "prometheus"])
        self.assertIn("hashed_api_key", settings["prometheus_exclude_labels"])
        self.assertIs(settings["drop_params"], True)
        self.assertNotIn("guardrails", config)
        self.assertNotIn("router_settings", config)

    def test_without_metrics_no_prometheus(self):
        settings = ll.litellm_config(LOCAL, SERVERS, GUARDRAILS, 600, False)["litellm_settings"]
        self.assertNotIn("callbacks", settings)
        self.assertNotIn("prometheus_exclude_labels", settings)

    def test_guardrails_by_name(self):
        config = ll.litellm_config(EXTERNAL, SERVERS, GUARDRAILS, 600, True)
        self.assertEqual(config["guardrails"][0]["guardrail_name"], "personal-data")
        self.assertIs(config["guardrails"][0]["litellm_params"]["default_on"], True)

    def test_no_secret_value_and_no_unknown_key_reaches_the_file(self):
        text = yaml.safe_dump(ll.litellm_config(EXTERNAL, SERVERS, GUARDRAILS, 600, True))
        self.assertNotIn("litellm-servidorext-openrouter-key", text)
        self.assertNotIn("\nkey:", text)
        self.assertNotIn("server:", text)


class SecretEnv(unittest.TestCase):
    def test_master_key_servers_and_provider_keys(self):
        self.assertEqual(ll.litellm_secret_env(LOCAL, SERVERS, "litellm-servidor-master-key"), [
            {"var": "LITELLM_MASTER_KEY", "entry": "litellm-servidor-master-key"},
            {"var": "LITELLM_SERVER_STT_KEY", "entry": "stt-api-key"},
            {"var": "LITELLM_SERVER_VLLM_QWEN_KEY", "entry": "vllm-qwen-api-key"},
        ])
        self.assertEqual(ll.litellm_secret_env(EXTERNAL, SERVERS, "litellm-servidorext-master-key")[1:], [
            {"var": "OPENROUTER_API_KEY", "entry": "litellm-servidorext-openrouter-key"},
        ])


class PersonalData(unittest.TestCase):
    """The regular expressions of personal-data, with fictitious values (Python's re, as LiteLLM)."""

    PATTERNS = {p["name"]: re.compile(p["pattern"]) for p in DEFAULTS["litellm_personal_data_patterns"]
                if p["pattern_type"] == "regex"}
    FOUND = {
        "iban": ["ES91 2100 0418 4502 0005 1332", "ES9121000418450200051332", "DE89370400440532013000"],
        "es_dni": ["12345678Z", "12345678-Z"],
        "es_nie": ["X1234567L", "Y-1234567-X"],
        "es_phone": ["612 345 678", "+34 912345678", "Llámame al 699112233."],
    }
    NOT_FOUND = {
        "iban": ["ES91", "2026-12-01"],
        "es_dni": ["1234567Z", "123456789Z", "12345678"],
        "es_nie": ["A1234567L"],
        "es_phone": ["12345", "1.234.567 euros", "512 345 678", "6123456789012"],
    }

    def test_every_prebuilt_pattern_is_one_litellm_documents(self):
        documented = {"us_ssn", "email", "us_phone", "visa", "mastercard", "amex", "aws_access_key",
                      "aws_secret_key", "github_token"}
        prebuilt = {p["pattern_name"] for p in DEFAULTS["litellm_personal_data_patterns"] if p["pattern_type"] == "prebuilt"}
        self.assertLessEqual(prebuilt, documented)
        self.assertEqual({p["action"] for p in DEFAULTS["litellm_personal_data_patterns"]}, {"BLOCK"})

    def test_found(self):
        for name, samples in self.FOUND.items():
            for sample in samples:
                with self.subTest(name=name, sample=sample):
                    self.assertTrue(self.PATTERNS[name].search(sample))

    def test_not_found(self):
        for name, samples in self.NOT_FOUND.items():
            for sample in samples:
                with self.subTest(name=name, sample=sample):
                    self.assertFalse(self.PATTERNS[name].search(sample))


if __name__ == "__main__":
    unittest.main()
