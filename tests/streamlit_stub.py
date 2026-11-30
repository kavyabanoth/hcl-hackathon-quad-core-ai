"""A minimal fake of the Streamlit calls this app uses.

It lets the view code run without Streamlit to catch Python errors and check
what would be shown. It is NOT Streamlit and proves nothing about real widget
behaviour; test_app_streamlit.py covers that when Streamlit is installed.
"""
import types


class _Block:
    def __init__(self, stub):
        self._stub = stub

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __getattr__(self, name):
        return getattr(self._stub, name)


def build(clicks=(), values=None, files=(), session=None):
    values = values or {}
    st = types.ModuleType("streamlit")
    st.shown = []
    st.session_state = session if session is not None else {}
    st.sidebar = _Block(st)

    def record(kind):
        def show(*args, **kwargs):
            st.shown.append((kind, args[0] if args else None))
        return show

    for kind in ("title", "subheader", "write", "markdown", "caption", "text", "info",
                 "warning", "error", "success", "pyplot", "dataframe", "metric",
                 "set_page_config"):
        setattr(st, kind, record(kind))

    def choose(label, options, key=None, **kwargs):
        return values.get(key, list(options)[0])

    st.radio = st.selectbox = choose
    def multiselect(label, options, key=None, **kwargs):
        if "multi" in values:
            st.session_state[key] = [options[i] for i in values["multi"]]
        return st.session_state[key]

    st.multiselect = multiselect
    st.button = lambda label, key=None, disabled=False, **kw: (
        not disabled and (key in clicks or label in clicks))
    st.form_submit_button = lambda label, disabled=False, **kw: not disabled and label in clicks
    st.text_input = lambda label, key=None, **kw: values.get(key, "")
    st.file_uploader = lambda *a, **kw: [
        types.SimpleNamespace(name=n, getvalue=lambda d=d: d) for n, d in files]
    st.tabs = lambda names: [_Block(st) for _ in names]
    st.columns = lambda n: [_Block(st) for _ in range(n)]
    st.spinner = st.form = st.expander = lambda *a, **kw: _Block(st)
    return st
