namespace StarSpire.Host;

public partial class App : System.Windows.Application
{
    private readonly string url;

    public App(string backendUrl)
    {
        url = backendUrl;
    }

    protected override void OnStartup(System.Windows.StartupEventArgs e)
    {
        base.OnStartup(e);
        ShutdownMode = System.Windows.ShutdownMode.OnMainWindowClose;
        MainWindow = new MainWindow(url);
        MainWindow.Show();
    }
}
