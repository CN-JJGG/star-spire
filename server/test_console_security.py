"""控制台开发者口令授权：Ed25519 验签、scrypt 派生与授权凭证文件。

这里只用测试自己的口令 + patch 出来的测试公钥；仓库里不出现真实口令（也不出现它的哈希）。
"""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime" / "Runtime" / "Archipelago"))

import slay_console_security as security  # noqa: E402

TEST_PASSWORD = "spire-test-passphrase"
TEST_PUBLIC_KEY = security.derive_public_key(TEST_PASSWORD)
SCOPE = "commander:mengsk"

# RFC 8032 §7.1 的官方测试向量：(seed, public, message, signature)
VECTORS = (
    ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
     "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a",
     "",
     "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
    ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
     "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c",
     "72",
     "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),
    ("c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7",
     "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025",
     "af82",
     "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a"),
    ("833fe62409237b9d62ec77587520911e9a759cec1d19755b7da901b96dca3d42",
     "ec172b93ad5e563bf4932c70e1245034c35467ef2efd4d64ebf819683467e2bf",
     "ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f",
     "dc2a4459e7369633a52b1bf277839a00201009a3efbf3ecb69bea2186c26b58909351fc9ac90b3ecfdfbc7c66431e0303dca179c138ac17ad9bef1177331a704"),
)


def signed_grant(scope=SCOPE, password=TEST_PASSWORD):
    return security.issue_grant(password, scope)


class Ed25519Test(unittest.TestCase):
    def test_rfc8032_vectors(self):
        for seed, public, message, signature in VECTORS:
            with self.subTest(public=public[:16]):
                self.assertEqual(security.ed25519_public_key(bytes.fromhex(seed)).hex(), public)
                self.assertEqual(security.ed25519_sign(bytes.fromhex(seed), bytes.fromhex(message)).hex(), signature)
                self.assertTrue(security.ed25519_verify(bytes.fromhex(public), bytes.fromhex(message),
                                                        bytes.fromhex(signature)))

    def test_verify_rejects_tampering_and_bad_encodings(self):
        _, public, message, signature = VECTORS[1]
        key, body, good = bytes.fromhex(public), bytes.fromhex(message), bytes.fromhex(signature)
        self.assertTrue(security.ed25519_verify(key, body, good))
        self.assertFalse(security.ed25519_verify(key, b"\x73", good))            # 换了消息
        self.assertFalse(security.ed25519_verify(key, body, good[:-1] + bytes([good[-1] ^ 1])))  # 改了签名字节
        self.assertFalse(security.ed25519_verify(key, body, good[:63]))          # 长度错
        self.assertFalse(security.ed25519_verify(key, body, good + b"\x00"))
        self.assertFalse(security.ed25519_verify(key[:31], body, good))
        # S 加一个 L：数学上等价，但不是规范签名，必须拒绝
        order = int.from_bytes(good[32:], "little") + security._L
        self.assertFalse(security.ed25519_verify(key, body, good[:32] + order.to_bytes(32, "little")))
        # 非规范的点编码（y >= p）与 x=0 却置了符号位
        self.assertFalse(security.ed25519_verify(b"\xff" * 32, body, good))
        self.assertFalse(security.ed25519_verify(bytes.fromhex("01" + "00" * 30 + "80"), body, good))
        self.assertFalse(security.ed25519_verify(key, body, b""))


class PasswordDerivationTest(unittest.TestCase):
    def test_derivation_is_scrypt_then_ed25519(self):
        seed = hashlib.scrypt(TEST_PASSWORD.encode("utf-8"), salt=security._KDF_SALT, n=security._KDF_N,
                              r=security._KDF_R, p=security._KDF_P, maxmem=security._KDF_MAXMEM,
                              dklen=security._KDF_DKLEN)
        self.assertEqual(len(seed), 32)
        self.assertEqual(security.derive_public_key(TEST_PASSWORD), security.ed25519_public_key(seed).hex())
        self.assertEqual(security.derive_public_key(TEST_PASSWORD), TEST_PUBLIC_KEY)
        self.assertNotEqual(security.derive_public_key(TEST_PASSWORD + "!"), TEST_PUBLIC_KEY)

    def test_embedded_key_is_only_a_public_key(self):
        self.assertRegex(security.PUBLIC_KEY_HEX, r"\A[0-9a-f]{64}\Z")
        self.assertNotEqual(security.PUBLIC_KEY_HEX, TEST_PUBLIC_KEY)
        # 真实公钥不对测试口令开门
        self.assertFalse(security.verify_password(TEST_PASSWORD))
        self.assertFalse(security.verify_password(""))

    def test_verify_password_matches_patched_key(self):
        with patch.object(security, "PUBLIC_KEY_HEX", TEST_PUBLIC_KEY):
            self.assertTrue(security.verify_password(TEST_PASSWORD))
            self.assertFalse(security.verify_password(TEST_PASSWORD + "x"))
            self.assertFalse(security.verify_password(""))
            self.assertFalse(security.verify_password(None))


class GrantTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(security, "PUBLIC_KEY_HEX", TEST_PUBLIC_KEY))
        security.reset_throttle()

    def test_issue_and_verify_round_trip(self):
        grant = signed_grant()
        self.assertEqual(set(grant), {"version", "scope", "issued_at", "nonce", "sig"})
        self.assertEqual(grant["version"], 2)
        self.assertEqual(grant["scope"], SCOPE)
        self.assertIsInstance(grant["issued_at"], int)
        self.assertRegex(grant["nonce"], r"\A[0-9a-f]{32}\Z")
        self.assertRegex(grant["sig"], r"\A[0-9a-f]{128}\Z")
        self.assertTrue(security.verify_grant(grant, SCOPE))
        self.assertNotEqual(signed_grant()["nonce"], grant["nonce"])       # 每次签发都不一样

    def test_wrong_password_is_refused_without_leaking_it(self):
        with self.assertRaises(security.AuthorizationError) as caught:
            security.issue_grant(TEST_PASSWORD + "wrong", SCOPE)
        self.assertNotIn(TEST_PASSWORD, str(caught.exception))
        self.assertEqual(str(caught.exception), "口令无效或无权执行该命令。")
        self.assertFalse(security.verify_password(TEST_PASSWORD + "wrong"))

    def test_scope_must_be_whitelisted(self):
        for scope in ("commander:raynor", "commander:nobody", "../escape", "", None):
            with self.subTest(scope=scope), self.assertRaises(ValueError):
                security.issue_grant(TEST_PASSWORD, scope)
        self.assertFalse(security.verify_grant(signed_grant(), "commander:artanis"))

    def test_tampered_grants_are_refused(self):
        grant = signed_grant()
        tampered = [
            {**grant, "scope": "commander:artanis"},          # 换 scope（签名仍是原 scope 的）
            {**grant, "issued_at": grant["issued_at"] + 1},   # 改 payload
            {**grant, "nonce": "0" * 32},
            {**grant, "sig": ("0" if grant["sig"][0] != "0" else "1") + grant["sig"][1:]},
            {**grant, "sig": grant["sig"].upper()},
            {**grant, "version": 1},
            {**grant, "version": True},
            {**grant, "issued_at": str(grant["issued_at"])},
            {**grant, "issued_at": True},
            {**grant, "extra": "field"},
            {key: value for key, value in grant.items() if key != "nonce"},
            {key: value for key, value in grant.items() if key != "sig"},
        ]
        for candidate in tampered:
            with self.subTest(candidate=sorted(candidate)):
                self.assertFalse(security.verify_grant(candidate, SCOPE))
        for garbage in (None, [], "grant", {}, {"version": 2}, b"{}"):
            self.assertFalse(security.verify_grant(garbage, SCOPE))

    def test_old_style_files_are_not_grants(self):
        for legacy in ({"version": 1}, {"version": 1, "name": "old", "parts": {"back": "brood"}},
                       {"scope": SCOPE, "sig": "0" * 128}):
            self.assertFalse(security.verify_grant(legacy, SCOPE))


class GrantFileTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(security, "PUBLIC_KEY_HEX", TEST_PUBLIC_KEY))
        security.reset_throttle()
        self.config = Path(self.enterContext(tempfile.TemporaryDirectory())) / "Config"

    def test_paths_are_fixed_and_safe(self):
        self.assertEqual(security.grant_path(self.config, "commander:mengsk"),
                         self.config / "console_grants" / "commander_mengsk.json")
        self.assertEqual(security.grant_path(self.config, "experiment:abathur"),
                         self.config / "console_grants" / "experiment_abathur.json")
        for bad in ("../commander:mengsk", "commander:mengsk/../x", "commander:nobody"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                security.grant_path(self.config, bad)

    def test_write_is_atomic_and_verifiable(self):
        grant = signed_grant()
        path = security.write_grant(self.config, SCOPE, grant)
        self.assertEqual(path, self.config / "console_grants" / "commander_mengsk.json")
        self.assertEqual(json.loads(path.read_text("utf-8")), grant)
        self.assertEqual([entry.name for entry in path.parent.iterdir()], ["commander_mengsk.json"])
        self.assertTrue(security.has_valid_grant(self.config, SCOPE))
        self.assertFalse(security.has_valid_grant(self.config, "commander:artanis"))

    def test_invalid_grant_is_never_written(self):
        grant = {**signed_grant(), "scope": "commander:artanis"}
        with self.assertRaises(ValueError):
            security.write_grant(self.config, SCOPE, grant)
        self.assertFalse(security.has_valid_grant(self.config, SCOPE))

    def test_corrupt_or_missing_files_are_refused(self):
        self.assertFalse(security.has_valid_grant(self.config, SCOPE))          # 目录都不存在
        path = security.grant_path(self.config, SCOPE)
        path.parent.mkdir(parents=True)
        for payload in (b"", b"{", b"[]", b'{"version": 1}', b"\xff\xfe", b"null",
                        json.dumps(signed_grant("commander:artanis")).encode("utf-8")):
            with self.subTest(payload=payload[:16]):
                path.write_bytes(payload)
                self.assertFalse(security.has_valid_grant(self.config, SCOPE))
        path.write_bytes(json.dumps(signed_grant()).encode("utf-8"))
        self.assertTrue(security.has_valid_grant(self.config, SCOPE))


class CommanderAccessTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(security, "PUBLIC_KEY_HEX", TEST_PUBLIC_KEY))
        security.reset_throttle()
        self.config = Path(self.enterContext(tempfile.TemporaryDirectory())) / "Config"
        self.config.mkdir()

    def test_first_three_commanders_are_available_and_unknown_never_is(self):
        for commander in ("raynor", "kerrigan", "artanis"):
            with self.subTest(commander=commander):
                self.assertTrue(security.commander_available(self.config, commander))
        for unknown in ("nobody", "", None, "raynor ", "RAynor", "mengsk"):
            with self.subTest(unknown=unknown):
                self.assertFalse(security.commander_available(self.config, unknown))

    def test_mengsk_needs_any_initial_commander_clear_or_grant(self):
        self.assertFalse(security.commander_available(self.config, "mengsk"))
        # 任意一位初始指挥官通关一周目都解锁蒙斯克。
        for cleared in ("raynor", "kerrigan", "artanis"):
            with self.subTest(cleared=cleared):
                (self.config / "commander_progression.json").write_text(
                    json.dumps({"version": 1, "clears": {cleared: 1}}), encoding="utf-8")
                self.assertTrue(security.commander_available(self.config, "mengsk"))
        (self.config / "commander_progression.json").write_text(
            json.dumps({"version": 1, "clears": {"mengsk": 1, "nobody": 1}}), encoding="utf-8")
        self.assertFalse(security.commander_available(self.config, "mengsk"))

    def test_mengsk_accepts_a_signed_grant_and_ignores_plaintext_files(self):
        # 旧版明文解锁文件没有签名，不算解锁
        (self.config / "mengsk_code_unlock.json").write_text('{"version": 1}', encoding="utf-8")
        self.assertFalse(security.commander_available(self.config, "mengsk"))
        security.write_grant(self.config, "commander:mengsk", signed_grant("commander:mengsk"))
        self.assertTrue(security.commander_available(self.config, "mengsk"))

    def test_corrupt_progression_file_unlocks_nothing(self):
        (self.config / "commander_progression.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(security.progression_clears(self.config), {})
        self.assertFalse(security.commander_available(self.config, "mengsk"))
        self.assertTrue(security.commander_available(self.config, "artanis"))

    def test_experiments_need_their_own_grant(self):
        for commander in ("abathur", "dehaka", "stukov"):
            self.assertFalse(security.commander_available(self.config, commander))
        (self.config / "dehaka_lab_unlock.json").write_text('{"version": 1}', encoding="utf-8")
        (self.config / "abathur_lab.json").write_text('{"version": 1}', encoding="utf-8")
        for commander in ("abathur", "dehaka", "stukov"):
            self.assertFalse(security.commander_available(self.config, commander))
        security.write_grant(self.config, "experiment:dehaka", signed_grant("experiment:dehaka"))
        self.assertTrue(security.commander_available(self.config, "dehaka"))
        self.assertFalse(security.commander_available(self.config, "stukov"))


class ThrottleTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(security, "PUBLIC_KEY_HEX", TEST_PUBLIC_KEY))
        security.reset_throttle()
        self.addCleanup(security.reset_throttle)

    def test_failures_never_lock_out_the_right_password(self):
        for _ in range(security._FAILURE_THRESHOLD + 1):
            with self.assertRaises(security.AuthorizationError):
                security.issue_grant("nope", SCOPE)
        self.assertGreater(security._throttle_delay(), 0)
        with patch.object(security.time, "sleep") as sleep:
            self.assertTrue(security.verify_password(TEST_PASSWORD))
        self.assertTrue(sleep.called)                     # 失败后先等一等
        self.assertEqual(security._throttle_delay(), 0)   # 成功一次就清零


if __name__ == "__main__":
    unittest.main()
