"""Verify Windows MIME overrides without starting a server or opening sockets."""
import mimetypes
import unittest
from server.static_types import configure_static_types


class StaticTypesTests(unittest.TestCase):
    def test_overrides_bad_registry_types(self):
        mimetypes.init()
        for extension in ('.mjs', '.js', '.wasm'):
            mimetypes.add_type('text/plain', extension)
        configure_static_types()
        self.assertEqual(mimetypes.guess_type('controller.mjs')[0], 'text/javascript')
        self.assertEqual(mimetypes.guess_type('app.js')[0], 'text/javascript')
        self.assertEqual(mimetypes.guess_type('model.wasm')[0], 'application/wasm')


if __name__ == '__main__':
    unittest.main()
