"""冒烟测试：确认包可导入、pytest 配置生效。"""


def test_import_package():
    import pyt_plus

    assert pyt_plus.__doc__
