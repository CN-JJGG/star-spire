"""Host the original interactive Dehaka workbench inside the launcher's facility pane."""
import asyncio
import os
from types import SimpleNamespace

def attach_surface(window,parent):
    import ctypes
    from ctypes import wintypes as w
    api=ctypes.WinDLL("user32",use_last_error=True)
    def native(name,returns,*args):
        fn=getattr(api,name)
        fn.restype=returns
        fn.argtypes=args
        return fn
    valid=native("IsWindow",w.BOOL,w.HWND)
    if not valid(parent):raise RuntimeError("进化腔页面已经关闭。")
    child=int(window.get_window_info().window)
    get_style=native("GetWindowLongW",w.LONG,w.HWND,ctypes.c_int)
    set_style=native("SetWindowLongW",w.LONG,w.HWND,ctypes.c_int,w.LONG)
    set_parent=native("SetParent",w.HWND,w.HWND,w.HWND)
    get_parent=native("GetParent",w.HWND,w.HWND)
    set_position=native("SetWindowPos",w.BOOL,w.HWND,w.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,w.UINT)
    rect=native("GetClientRect",w.BOOL,w.HWND,ctypes.POINTER(w.RECT))
    # Start hidden. Turn the SDL surface into a borderless child before showing it.
    set_style(child,-16,(get_style(child,-16)&~0x80CF0000)|0x40000000)
    set_style(child,-20,get_style(child,-20)&~0x40000)
    set_parent(child,parent)
    if get_parent(child)!=parent:raise RuntimeError("无法连接启动器内的进化腔视图。")
    from kivy.metrics import Metrics
    dpi_for=native("GetDpiForWindow",w.UINT,w.HWND)
    def update_scale():
        # SDL normally asks for the active top-level window. WPF owns that
        # window on a different thread, so read the DPI of our actual host.
        dpi=float(dpi_for(parent) or 96)
        window.dpi=dpi
        window._density=dpi/96
        Metrics.dpi=dpi
        Metrics.density=dpi/96
    window._update_density_and_dpi=update_scale
    update_scale()
    previous=None
    def fit(*_):
        nonlocal previous
        if not valid(parent) or not valid(child):
            return False
        box=w.RECT()
        if rect(parent,ctypes.byref(box)):
            size=(max(1,box.right),max(1,box.bottom))
            if size!=previous:
                update_scale()
                set_position(child,0,0,0,*size,0x34)
                previous=size
        return True
    fit()
    window.show()
    return fit


async def edit(s,ctx,host):
    # Configure SDL before creating its first window. It becomes visible only
    # after Windows has attached it to the WPF page's native client area.
    os.environ["KIVY_NO_ARGS"]="1"
    from kivy.config import Config
    Config.set("graphics","window_state","hidden")
    Config.set("graphics","borderless","1")
    from kivy.base import EventLoop,async_runTouchApp
    from kivy.core.window import Window
    from facility import Facility
    from slay_dehaka_ui import EvolutionEditor
    done=asyncio.Event()
    fit=attach_surface(Window,host)
    editor=None
    try:
        if EventLoop.status!="started":
            await async_runTouchApp(embedded=True,async_lib="asyncio")
        editor=EvolutionEditor(SimpleNamespace(ctx=ctx,_slay_end_modal=done.set),s)
        Window.unbind(size=editor.resize)
        editor.popup.size_hint=(1,1)
        shop=Facility(s,ctx)
        strip=editor.BoxLayout(size_hint_y=None,height=editor.dp(38),spacing=editor.dp(5))
        editor.popup.content.add_widget(strip,index=1)
        def buy(token):
            ok=shop.buy(token)
            if ok:
                from slay_dehaka_genetics import state
                capacity=state(s,ctx)["organ_capacity"]
                if editor.draft["organ_capacity"]!=capacity:
                    editor.draft["organ_capacity"]=capacity
                    editor.refresh()
            render_offers()
            editor.notify("购买成功" if ok else "商品或余额已变动",error=not ok)
        def render_offers():
            data=shop.snapshot()
            strip.clear_widgets()
            strip.add_widget(editor.text("德哈卡科技 · 军费 "+str(data["credits"]),12))
            for row in [*data["offers"],*data["services"]]:
                button=editor.action(row["name"]+"  "+str(row["price"]),lambda _,t=row["token"]:buy(t),font=12)
                button.disabled=not row["eligible"]
                strip.add_widget(button)
        render_offers()
        editor.popup.open(animation=False)
        while not done.is_set() and not EventLoop.quit and fit():
            await EventLoop.async_idle()
            Window.mainloop()
    finally:
        if editor and not editor._closed:
            editor.popup.dismiss(animation=False)
        Window.hide()
