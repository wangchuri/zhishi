"""iOS 平台路径抽象的单测（不需要 macOS/Xcode）。

验证三件事：
1. iOS 数据目录必须来自 ZHISHI_IOS_DATA（Application Support），不是 App Bundle；
2. iOS 前端资源位于只读资源根的 web/；
3. Android / 桌面既有行为不变。
"""

from __future__ import annotations

import sys

from src.core import paths


def test_ios_data_dir_comes_from_application_support(monkeypatch, tmp_path):
    support = tmp_path / "Application Support" / "Zhishi"
    monkeypatch.setenv("ZHISHI_IOS", "1")
    monkeypatch.setenv("ZHISHI_IOS_DATA", str(support))
    monkeypatch.delenv("ZHISHI_ANDROID", raising=False)

    assert paths.is_ios() is True
    assert paths.is_mobile() is True
    assert paths.runtime_dir() == support
    # 不能把可写数据落到只读 App 资源根/backend 目录
    assert paths.runtime_dir() != paths.resource_dir()
    assert paths.frontend_dist_dir() == paths.resource_dir() / "web"


def test_ios_detected_by_sys_platform(monkeypatch, tmp_path):
    monkeypatch.delenv("ZHISHI_IOS", raising=False)
    monkeypatch.delenv("ZHISHI_ANDROID", raising=False)
    monkeypatch.setattr(sys, "platform", "ios")
    monkeypatch.setenv("ZHISHI_IOS_DATA", str(tmp_path / "support"))

    assert paths.is_ios() is True
    assert paths.runtime_dir() == tmp_path / "support"


def test_android_behavior_unchanged(monkeypatch, tmp_path):
    data = tmp_path / "android-files"
    monkeypatch.delenv("ZHISHI_IOS", raising=False)
    monkeypatch.setenv("ZHISHI_ANDROID", "1")
    monkeypatch.setenv("ZHISHI_ANDROID_DATA", str(data))

    assert paths.is_android() is True
    assert paths.is_ios() is False
    assert paths.runtime_dir() == data
    assert paths.frontend_dist_dir() == paths.resource_dir() / "web"


def test_desktop_behavior_unchanged(monkeypatch, tmp_path):
    monkeypatch.delenv("ZHISHI_IOS", raising=False)
    monkeypatch.delenv("ZHISHI_ANDROID", raising=False)
    monkeypatch.setattr(sys, "platform", "win32" if sys.platform == "win32" else sys.platform)

    assert paths.is_ios() is False
    assert paths.is_mobile() is False
    assert paths.frontend_dist_dir() == paths.runtime_dir() / "frontend" / "dist"
