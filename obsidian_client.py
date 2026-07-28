# -*- coding: utf-8 -*-
"""
Obsidian Local REST API 客户端 (HTTPS + API Key)
=================================================
端口: 27124 (HTTPS, 自签名证书)
API Key: 从 data.json 读取

用法:
  from obsidian_client import write_to_vault
  write_to_vault("02_Active_Sessions/notes.md", content)
"""

import json, os, ssl, urllib.parse, urllib.request, urllib.error
from typing import Optional

DEFAULT_PORT = 27124
DEFAULT_HOST = "127.0.0.1"
API_KEY = "ba16f8c7c16e2a6fcbc3c57161407c098bbbad3e83b849c863d79a396c1fa79c"


class ObsidianClient:
    """Obsidian Local REST API 封装（HTTPS）"""

    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, api_key: str = API_KEY):
        self.base_url = f"https://{host}:{port}"
        self.api_key = api_key
        self._available: Optional[bool] = None
        # 自签名证书 — 跳过验证
        self._ssl_ctx = ssl.create_default_context()
        self._ssl_ctx.check_hostname = False
        self._ssl_ctx.verify_mode = ssl.CERT_NONE

    def _encode_path(self, path: str) -> str:
        """URL 编码路径中的中文字符"""
        parts = path.split('/')
        return '/'.join(urllib.parse.quote(p, safe='') for p in parts)

    def _request(self, method: str, path: str, data: Optional[dict] = None) -> str:
        """发送请求。文件读取返回纯文本，其他返回 JSON 字符串。"""
        url = f"{self.base_url}{self._encode_path(path)}"
        body = json.dumps(data).encode('utf-8') if data else None
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json; charset=utf-8",
        }
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5, context=self._ssl_ctx) as resp:
                raw = resp.read().decode('utf-8')
                return raw
        except urllib.error.HTTPError as e:
            err_body = e.read().decode('utf-8') if e.fp else ""
            raise ConnectionError(f"Obsidian API error {e.code}: {err_body[:200]}")
        except urllib.error.URLError as e:
            raise ConnectionError(f"Cannot connect to Obsidian: {e.reason}")

    def ping(self) -> bool:
        try:
            self._request("GET", "/")
            self._available = True
            return True
        except Exception:
            self._available = False
            return False

    @property
    def available(self) -> bool:
        if self._available is None:
            self.ping()
        return self._available

    def read_file(self, vault_path: str) -> str:
        """读取 Vault 中的文件内容（返回纯文本）"""
        return self._request("GET", f"/vault/{vault_path}")

    def write_file(self, vault_path: str, content: str) -> bool:
        """写入 Vault 中的文件"""
        try:
            self._request("PUT", f"/vault/{vault_path}", {"content": content})
            return True
        except Exception as e:
            print(f"  ⚠ Obsidian 写入失败: {e}")
            return False

    def list_directory(self, vault_path: str = "") -> dict:
        """列出目录内容（返回 JSON）"""
        raw = self._request("GET", f"/vault/{vault_path}/")
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"error": "not json", "raw": raw[:200]}


_client: Optional[ObsidianClient] = None


def get_client() -> ObsidianClient:
    global _client
    if _client is None:
        _client = ObsidianClient()
    return _client


def write_to_vault(vault_path: str, content: str) -> bool:
    """便捷函数：写入 Obsidian Vault。若 API 不可用则静默降级。"""
    try:
        client = get_client()
        if not client.available:
            return False
        return client.write_file(vault_path, content)
    except Exception as e:
        print(f"  ⚠ Obsidian 写入失败 ({vault_path}): {e}")
        return False
