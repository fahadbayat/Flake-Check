import random
import time

shared = []

def test_always_passes():
    assert 1 + 1 == 2

def test_random_flaky():
    # يفشل تقريباً 30% من المرات
    assert random.random() > 0.3

def test_timing_flaky():
    start = time.time()
    time.sleep(0.05)
    # يفشل إذا اجتمع بطء بالجهاز
    assert time.time() - start < 0.0505

def test_order_a():
    shared.append("a")
    assert len(shared) == 1

def test_order_b():
    # يعتمد على ترتيب التنفيذ: ينجح بس إذا شغّل test_order_a قبله
    assert shared == ["a"]