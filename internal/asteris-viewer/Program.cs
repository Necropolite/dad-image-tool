using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal static class Program
{
    internal static bool Trusted(string value)
    {
        Uri u;
        return Uri.TryCreate(value, UriKind.Absolute, out u) && u.Scheme == "https" &&
            u.IsDefaultPort && String.IsNullOrEmpty(u.UserInfo) &&
            (u.Host.Equals("asteris.com", StringComparison.OrdinalIgnoreCase) ||
            u.Host.EndsWith(".asteris.com", StringComparison.OrdinalIgnoreCase));
    }

    internal static bool TrustedShare(string value)
    {
        Uri u;
        return Trusted(value) && Uri.TryCreate(value, UriKind.Absolute, out u) &&
            u.Host.Equals("keystone.asteris.com", StringComparison.OrdinalIgnoreCase) &&
            u.AbsolutePath == "/" && String.IsNullOrEmpty(u.Query) &&
            Regex.IsMatch(u.Fragment, @"^#/share/[^/?#]+/share-request/[^/?#]+/share-recipient/[^/?#]+/?$");
    }

    [STAThread]
    private static int Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "--self-test")
        {
            try { return String.IsNullOrWhiteSpace(CoreWebView2Environment.GetAvailableBrowserVersionString()) ? 2 : 0; }
            catch { return 2; }
        }
        bool automatic = args.Length == 2 && args[1] == "--auto-jpeg";
        if (!automatic && args.Length != 1) return 2;
        try
        {
            string root = Path.GetFullPath(args[0]);
            string request = Path.Combine(root, "request.txt");
            string url = File.ReadAllText(request).Trim();
            File.Delete(request);
            if (!TrustedShare(url)) return 2;
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            using (var viewer = new StudyWindow(root, url, automatic))
            {
                Application.Run(viewer);
                return viewer.Failed ? 2 : viewer.ImportRequested ? 0 : 1;
            }
        }
        catch { return 2; } // Never print a study URL or file path.
    }
}

internal sealed class StudyWindow : Form
{
    private readonly WebView2 browser = new WebView2 { Dock = DockStyle.Fill };
    private readonly Label state = new Label { AutoSize = true, Margin = new Padding(3, 8, 4, 3) };
    private readonly Button import = new Button { AutoSize = true, Enabled = false, Text = "Import downloads" };
    private readonly string root;
    private readonly string url;
    private readonly bool automatic;
    private readonly Timer drive = new Timer { Interval = 750 };
    private readonly DateTime deadline = DateTime.UtcNow.AddSeconds(110);
    private bool inTick, clickedActions, clickedJpeg, sawTransfer;
    private const string DriveScript = @"(phase => {
        const visible = el => el.getClientRects().length > 0 &&
            getComputedStyle(el).visibility !== 'hidden' &&
            !el.disabled && el.getAttribute('aria-disabled') !== 'true';
        const exact = (el, label) => [el.textContent, el.getAttribute('aria-label')]
            .filter(Boolean).some(txt => txt.replace(/\s+/g, ' ').trim().toUpperCase() === label);
        const buttons = Array.from(document.querySelectorAll('button,[role=button]')).filter(visible);
        const jpeg = buttons.filter(el => exact(el, 'DOWNLOAD JPEG IMAGES'));
        if (jpeg.length === 1) { jpeg[0].click(); return 'jpeg'; }
        if (phase === 0) {
            const actions = buttons.filter(el => exact(el, 'ACTIONS') &&
                /export images/i.test([el.getAttribute('title'), el.getAttribute('aria-description'),
                    el.getAttribute('aria-describedby') && document.getElementById(el.getAttribute('aria-describedby'))?.textContent].join(' ')));
            const matching = actions.length === 0 ? buttons.filter(el => exact(el, 'ACTIONS')) : actions;
            if (matching.length === 1) { matching[0].click(); return 'actions'; }
        }
        return 'wait';
    })";
    private readonly HashSet<CoreWebView2DownloadOperation> active = new HashSet<CoreWebView2DownloadOperation>();
    private int completed;
    private readonly HashSet<string> reserved = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
    internal bool ImportRequested { get; private set; }
    internal bool Failed { get; private set; }

    internal StudyWindow(string root, string url, bool automatic)
    {
        this.root = root; this.url = url; this.automatic = automatic;
        Text = "Dad Image Tool - Asteris study";
        Size = new Size(1060, 760); MinimumSize = new Size(640, 480);
        var top = new FlowLayoutPanel { Dock = DockStyle.Top, Height = 70, Padding = new Padding(8) };
        top.Controls.Add(import); top.Controls.Add(state);
        Controls.Add(browser); Controls.Add(top);
        state.Text = automatic ? "Downloading JPEGs automatically..." : "Choose JPEG in Asteris, then select Import downloads.";
        drive.Tick += DriveExport;
        FormClosed += (s, e) => drive.Dispose();
        import.Click += (s, e) => { ImportRequested = true; Close(); };
        Shown += Initialize;
        FormClosing += GuardExit;
    }

    private async void Initialize(object sender, EventArgs e)
    {
        try
        {
            var environment = await CoreWebView2Environment.CreateAsync(null, Path.Combine(root, "profile"));
            await browser.EnsureCoreWebView2Async(environment);
            var core = browser.CoreWebView2;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsWebMessageEnabled = false;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.IsGeneralAutofillEnabled = false;
            core.Settings.IsPasswordAutosaveEnabled = false;
            core.Settings.AreBrowserAcceleratorKeysEnabled = false;
            core.NavigationStarting += (s, a) => {
                if (!Program.Trusted(a.Uri))
                {
                    a.Cancel = true;
                    state.Text = "A page outside Asteris was blocked. Open the original email if needed.";
                }
            };
            core.FrameNavigationStarting += (s, a) => {
                if (a.Uri != "about:blank" && !Program.Trusted(a.Uri)) a.Cancel = true;
            };
            core.NewWindowRequested += (s, a) => {
                a.Handled = true;
                if (Program.Trusted(a.Uri)) core.Navigate(a.Uri);
            };
            core.PermissionRequested += (s, a) => a.State = CoreWebView2PermissionState.Deny;
            core.DownloadStarting += StartDownload;
            core.Navigate(url);
            if (automatic) drive.Start();
        }
        catch
        {
            Failed = true;
            if (!automatic) MessageBox.Show(this, "The study viewer could not start. Install or repair Microsoft Edge WebView2, or open the original email and download the JPEGs.", Text, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            Close();
        }
    }

    private async void DriveExport(object sender, EventArgs e)
    {
        if (inTick || IsDisposed) return;
        if (DateTime.UtcNow >= deadline) { Failed = true; Close(); return; }
        if (clickedJpeg || sawTransfer) return;
        if (browser.Source == null || !Program.TrustedShare(browser.Source.AbsoluteUri) ||
            !String.Equals(browser.Source.AbsoluteUri.TrimEnd('/'), url.TrimEnd('/'), StringComparison.Ordinal)) return;
        inTick = true;
        try
        {
            var result = await browser.CoreWebView2.ExecuteScriptAsync(DriveScript + (clickedActions ? "(1)" : "(0)"));
            if (result == "\"actions\"") clickedActions = true;
            if (result == "\"jpeg\"") clickedJpeg = true;
        }
        catch (Exception) { if (!IsDisposed) { Failed = true; Close(); } }
        finally { inTick = false; }
    }

    private void StartDownload(object sender, CoreWebView2DownloadStartingEventArgs e)
    {
        var operation = e.DownloadOperation;
        string extension = Path.GetExtension(e.ResultFilePath).ToLowerInvariant();
        string source = operation.Uri;
        if (source.StartsWith("blob:", StringComparison.OrdinalIgnoreCase)) source = source.Substring(5);
        if (!Program.Trusted(source) || !Program.Trusted(browser.Source.AbsoluteUri) ||
            Array.IndexOf(new[] { ".jpg", ".jpeg", ".png", ".zip" }, extension) < 0 ||
            (automatic && (sawTransfer || extension != ".zip" || !Program.TrustedShare(browser.Source.AbsoluteUri))))
        {
            e.Cancel = true;
            state.Text = "Choose a JPEG or a ZIP of JPEGs. Keep DICOM in the study viewer.";
            if (automatic) { Failed = true; BeginInvoke(new Action(Close)); }
            return;
        }
        var folder = Path.Combine(root, "downloads");
        Directory.CreateDirectory(folder);
        string name = Path.GetFileName(e.ResultFilePath);
        string destination = Path.Combine(folder, name);
        if (File.Exists(destination) || reserved.Contains(destination))
            destination = Path.Combine(folder, Guid.NewGuid().ToString("N").Substring(0, 8) + "-" + name);
        reserved.Add(destination);
        e.ResultFilePath = destination;
        e.Handled = true;
        active.Add(operation);
        if (automatic) sawTransfer = true;
        RefreshStatus();
        operation.StateChanged += (s, a) => {
            if (operation.State == CoreWebView2DownloadState.InProgress || !active.Remove(operation)) return;
            if (operation.State == CoreWebView2DownloadState.Completed)
            {
                try
                {
                    File.AppendAllLines(Path.Combine(root, "completed.txt"), new[] { Path.GetFileName(destination) });
                    completed++;
                }
                catch (IOException)
                {
                    Failed = true;
                    Close();
                    return;
                }
            }
            if (automatic)
            {
                ImportRequested = completed == 1 && active.Count == 0;
                Failed = !ImportRequested;
                BeginInvoke(new Action(Close));
            }
            else RefreshStatus();
        };
    }

    private void RefreshStatus()
    {
        if (IsDisposed) return;
        import.Enabled = !automatic && active.Count == 0 && completed > 0;
        state.Text = active.Count > 0 ? "Downloading... wait before importing." :
            completed > 0 ? completed + " download(s) ready. Choose Import downloads." :
            "No file downloaded. Choose the JPEG export in Asteris.";
    }

    private void GuardExit(object sender, FormClosingEventArgs e)
    {
        if (ImportRequested || automatic) return;
        if ((active.Count > 0 || completed > 0) &&
            MessageBox.Show(this, "Close the viewer without importing these downloads?", Text, MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes)
            e.Cancel = true;
    }
}
