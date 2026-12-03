"""Keep browser module types independent of Windows registry associations."""
import mimetypes


def configure_static_types():
    # Initialize first: Windows registry loading must not overwrite these mappings later.
    mimetypes.init()
    for extension in (".js", ".mjs"):
        mimetypes.add_type("text/javascript", extension)
    mimetypes.add_type("application/wasm", ".wasm")
