import unittest

from super13 import qr

# Checked against other QR software when this was written.
KNOWN = [
    532951679, 273482817, 391730269, 391322973, 391897693, 274068801, 534074751, 1156352,
    399142268, 361840209, 384174128, 338318034, 307697580, 153677397, 92207300, 212380834,
    222650756, 356333277, 309855308, 381440722, 331421175, 1174303, 532806492, 274050320,
    391602687, 391558560, 391120730, 273027506, 533861388]


class QrTest(unittest.TestCase):
    def test_known_code(self):
        rows = [int("".join("01"[d] for d in row), 2) for row in qr.code("http://192.168.1.20:5000/")]
        self.assertEqual(rows, KNOWN)

    def test_small(self):
        self.assertEqual(qr.small_address("192.168.1.20", 5000), "HTTP://192.168.1.20:5000")
        self.assertEqual(qr.small_address("192.168.229.29", 5000), "HTTP://3232294173:5000")
        longest = qr.small_address("255.255.255.255", 65535)
        self.assertEqual({len(row) for row in qr.code(longest, qr.SMALL)}, {21})
        qr.code("A" * qr.MAX_LETTERS, qr.SMALL)
        for bad in ("A" * 26, "http"):
            with self.assertRaises(ValueError):
                qr.code(bad, qr.SMALL)

    def test_longest_address_fits(self):
        text = "http://255.255.255.255:65535/"
        self.assertEqual({len(row) for row in qr.code(text)}, {qr.NORMAL.size})
        self.assertEqual(len(qr.terminal(text).splitlines()), 19)
        with self.assertRaises(ValueError):
            qr.code("x" * 43)
