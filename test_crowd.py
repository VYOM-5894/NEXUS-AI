from vision import CrowdFilter, reject_reason, np


def test_filters():
    img = np.zeros((480, 640, 3), np.uint8)
    img[100:170, 110:150] = 255
    box = [100 / 640, 90 / 480, 160 / 640, 180 / 480]
    head = dict(kind="person", box=box, confidence=0.46, head=True)
    assert reject_reason(head, img, []) == "screen"
    assert reject_reason(head, img, [box]) == "object"
    assert reject_reason(dict(head, box=[0.1, 0.1, 0.11, 0.5]), img, []) == "shape"
    state = CrowdFilter()
    assert not state.update([head], img, 0)
    assert len(state.update([head], img, 0.5)) == 1
    assert state.update([], img, 1)[0]["held"]
    assert not state.update([dict(head, reject="object")], img, 1.5)
    assert not state.update([head], img, 2)
    assert len(state.update([head], img, 2.5)) == 1
    assert not state.update([], img, 4.1)
    print("Screen, mask, geometry, confirmation and expiration passed")


if __name__ == "__main__":
    test_filters()
