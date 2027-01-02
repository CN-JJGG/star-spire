using System.Diagnostics;
using System.IO;
using System.Net.Http;
using System.Runtime.InteropServices;
using System.Text.Json;

namespace StarSpire.Host;

/// <summary>报错界面底部的反馈表（与网页端 apps/web/src/ui/FeedbackLink.tsx 同一颗链接）。</summary>
internal static class Feedback
{
    public const string Label = "尖塔反馈表";
    public const string Url = "https://docs.qq.com/sheet/DR2VyT0dmdWZGY3FI?tab=BB08J2";
}

/// <summary>外壳入口：先起 `python -m slay_web`，等 /api/health 200 再开窗；关窗先等后端收尾。</summary>
internal static class Program
{
    [DllImport("kernel32.dll")]
    private static extern bool AttachConsole(uint processId);

    [DllImport("kernel32.dll")]
    private static extern nint GetStdHandle(int selector);

    private static void NormalizeDataRoot()
    {
        var value = Environment.GetEnvironmentVariable("SLAY_DATA_DIR");
        if (string.IsNullOrWhiteSpace(value)) return;
        var exeDir = Path.GetDirectoryName(Environment.ProcessPath) ?? AppContext.BaseDirectory;
        var full = Path.GetFullPath(Path.IsPathRooted(value) ? value : Path.Combine(exeDir, value));
        Directory.CreateDirectory(full);
        Environment.SetEnvironmentVariable("SLAY_DATA_DIR", full);
    }

    [STAThread]
    private static int Main(string[] args)
    {
        var output = GetStdHandle(-11);
        if (output == 0 || output == -1) AttachConsole(uint.MaxValue);
        output = GetStdHandle(-11);
        var hasOutput = output != 0 && output != -1;
        try
        {
            NormalizeDataRoot();
            using var server = LauncherServer.Start(Options.Parse(args));
            Console.WriteLine(JsonSerializer.Serialize(new { port = new Uri(server.Url).Port, url = server.Url }));
            return new App(server.Url).Run();
        }
        catch (Exception error)
        {
            LauncherServer.Log("fatal", error.ToString());
            if (hasOutput) Console.Error.WriteLine(error.Message);
            // Win32 的 MessageBox 装不下可点的超链接：把反馈表按纯文本附在报错下面（其余报错界面是可点的链接）
            else System.Windows.MessageBox.Show($"{error.Message}\n\n{Feedback.Label}：{Feedback.Url}", "星际尖塔");
            return 1;
        }
    }
}

internal sealed record Options(string Python, string ServerDir, string? Port, string? Sc2Path, bool Fixtures)
{
    public static Options Parse(string[] args)
    {
        var serverDir = FindServerDir() ?? throw new DirectoryNotFoundException("找不到后端。请从星际尖塔仓库根目录运行启动器。");
        var root = Directory.GetParent(serverDir)!.FullName;
        var python = FindPython(root);
        string? port = null, sc2Path = null;
        var fixtures = false;
        var real = false;
        for (var index = 0; index < args.Length; index++)
        {
            var arg = args[index];
            switch (arg)
            {
                case "--fixtures": fixtures = true; break;
                case "--real": real = true; break;
                case "--port": port = ReadValue(arg); break;
                case "--sc2-path": sc2Path = ReadValue(arg); break;
                default: throw new ArgumentException($"未知启动参数：{arg}");
            }
            string ReadValue(string name) => ++index < args.Length && !args[index].StartsWith("--")
                ? args[index] : throw new ArgumentException($"{name} 缺少参数值。");
        }
        if (sc2Path is not null) sc2Path = Path.GetFullPath(sc2Path);
        return new Options(python, serverDir, port, sc2Path, fixtures && !real);
    }

    private static string FindPython(string root)
    {
        var explicitPython = Environment.GetEnvironmentVariable("SLAY_PYTHON");
        if (!string.IsNullOrWhiteSpace(explicitPython)) return explicitPython;

        var portableRoot = Environment.GetEnvironmentVariable("SLAY_PORTABLE_ROOT");
        if (!string.IsNullOrWhiteSpace(portableRoot))
        {
            var configured = Path.Combine(portableRoot, "Runtime", "Python", "python.exe");
            if (File.Exists(configured)) return Path.GetFullPath(configured);
        }

        var bundled = Path.Combine(root, "runtime", "Runtime", "Python", "python.exe");
        if (File.Exists(bundled)) return bundled;

        var localVenv = Path.Combine(root, ".venv", "Scripts", "python.exe");
        return File.Exists(localVenv) ? localVenv : "python";
    }

    private static string? FindServerDir()
    {
        var baseDir = Path.GetDirectoryName(Environment.ProcessPath) ?? AppContext.BaseDirectory;
        if (string.Equals(Path.GetFileNameWithoutExtension(Environment.ProcessPath), "dotnet", StringComparison.OrdinalIgnoreCase))
            baseDir = AppContext.BaseDirectory;
        string? bundledServer = null;
        for (var dir = new DirectoryInfo(baseDir); dir is not null; dir = dir.Parent)
        {
            var candidate = Path.Combine(dir.FullName, "server");
            if (!File.Exists(Path.Combine(candidate, "slay_web", "__main__.py"))) continue;
            // An extracted release can sit inside an older checkout. Its own complete
            // runtime and web build must win over an ancestor's development server.
            if (File.Exists(Path.Combine(dir.FullName, "runtime", "session.py")) &&
                File.Exists(Path.Combine(dir.FullName, "apps", "web", "dist", "index.html"))) return candidate;
            if (File.Exists(Path.Combine(dir.FullName, "apps", "host", "Launcher.csproj"))) return candidate;
            bundledServer ??= candidate;
        }
        return bundledServer;
    }
}

internal sealed class LauncherServer : IDisposable
{
    private static readonly HttpClient Http = new(new HttpClientHandler
    {
        UseProxy = false,
        AllowAutoRedirect = false,
    }) { Timeout = TimeSpan.FromSeconds(2) };
    private static readonly TimeSpan ShutdownTimeout = TimeSpan.FromSeconds(130);
    private readonly Process process;

    public string Url { get; }

    private LauncherServer(Process process, string url)
    {
        this.process = process;
        Url = url;
    }

    public static LauncherServer Start(Options options)
    {
        var info = new ProcessStartInfo(options.Python)
        {
            WorkingDirectory = options.ServerDir,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardInput = true,
            StandardInputEncoding = new System.Text.UTF8Encoding(false),
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardOutputEncoding = System.Text.Encoding.UTF8,
            StandardErrorEncoding = System.Text.Encoding.UTF8,
        };
        const string bootstrap = "import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); runpy.run_module('slay_web', run_name='__main__', alter_sys=True)";
        foreach (var arg in new[] { "-X", "utf8", "-c", bootstrap, options.ServerDir, "--parent-stdin" })
            info.ArgumentList.Add(arg);
        AddOption("--port", options.Port);
        AddOption("--sc2-path", options.Sc2Path);
        if (options.Fixtures) info.ArgumentList.Add("--fixtures");

        void AddOption(string name, string? value)
        {
            if (value is null) return;
            info.ArgumentList.Add(name);
            info.ArgumentList.Add(value);
        }

        var process = Process.Start(info) ?? throw new InvalidOperationException("无法启动后端进程。");
        var ready = new TaskCompletionSource<string?>(TaskCreationOptions.RunContinuationsAsynchronously);
        string? lastError = null;
        process.OutputDataReceived += (_, e) =>
        {
            Log("out", e.Data);
            if (e.Data is null) ready.TrySetResult(null);
            else if (ReadEndpoint(e.Data) is { } url) ready.TrySetResult(url);
        };
        process.ErrorDataReceived += (_, e) =>
        {
            Log("err", e.Data);
            if (e.Data is not null) Volatile.Write(ref lastError, e.Data);
        };
        try
        {
            process.BeginOutputReadLine();
            process.BeginErrorReadLine();
            var url = ready.Task.WaitAsync(TimeSpan.FromSeconds(25)).GetAwaiter().GetResult();
            if (url is not null)
            {
                VerifyBackend(url, process.Id);
                return new LauncherServer(process, url);
            }
            if (process.HasExited) process.WaitForExit();
            throw new InvalidOperationException($"后端没有就绪。{Volatile.Read(ref lastError)} 日志：{LogFile}");
        }
        catch (Exception error)
        {
            try { if (!process.HasExited) process.Kill(entireProcessTree: true); }
            catch (InvalidOperationException) { }
            finally { process.Dispose(); }
            if (error is TimeoutException)
                throw new InvalidOperationException($"后端启动超时。日志：{LogFile}", error);
            throw;
        }
    }

    private static string? ReadEndpoint(string line)
    {
        if (!line.StartsWith('{')) return null;
        try
        {
            using var doc = JsonDocument.Parse(line);
            var root = doc.RootElement;
            if (root.TryGetProperty("port", out var port) && port.ValueKind == JsonValueKind.Number &&
                port.TryGetInt32(out var number) && number is >= 1 and <= 65535 &&
                root.TryGetProperty("url", out var url) && url.ValueKind == JsonValueKind.String &&
                url.GetString() == $"http://127.0.0.1:{number}/") return url.GetString();
        }
        catch (JsonException) { }
        return null;
    }

    private static void VerifyBackend(string url, int processId)
    {
        using var response = Http.GetAsync(url + "api/health").GetAwaiter().GetResult();
        response.EnsureSuccessStatusCode();
        using var body = JsonDocument.Parse(response.Content.ReadAsStream());
        var pid = body.RootElement.GetProperty("pid").GetInt32();
        if (pid != processId)
            throw new InvalidOperationException($"服务健康检查返回了另一个进程（{pid}，预期 {processId}）。");
    }

    private static string LogFile => Path.Combine(Path.GetTempPath(), "star-spire", "host.log");

    public static void Log(string kind, string? line)
    {
        if (line is null) return;
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(LogFile)!);
            File.AppendAllText(LogFile, $"{DateTime.Now:HH:mm:ss} {kind} {line}\n");
        }
        catch (IOException) { }
    }

    public void Dispose()
    {
        try
        {
            process.StandardInput.Close();
            using var timeout = new CancellationTokenSource(ShutdownTimeout);
            process.WaitForExitAsync(timeout.Token).GetAwaiter().GetResult();
            if (process.ExitCode != 0) Log("shutdown", $"Backend exited with code {process.ExitCode}.");
        }
        catch (Exception error) when (error is IOException or OperationCanceledException)
        {
            Log("shutdown", error.Message);
            try { if (!process.HasExited) process.Kill(entireProcessTree: true); }
            catch (InvalidOperationException) { }
            catch (System.ComponentModel.Win32Exception killError) { Log("shutdown", killError.Message); }
        }
        finally { process.Dispose(); }
    }
}
