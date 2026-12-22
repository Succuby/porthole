// Porthole launcher: start/stop the screen app, auto-fix it when it stops
// working (watchdog), and pick what the screen shows (custom skin, picture, gaming, Ultron).
// Build: launcher\build.bat  (uses the C# compiler that ships with Windows)
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;

namespace UltronScreenLauncher
{
    static class Program
    {
        [STAThread]
        static void Main(string[] args)
        {
            bool created;
            var one = new Mutex(true, "Local\\UltronScreenLauncher", out created);
            var showEvt = new EventWaitHandle(false, EventResetMode.AutoReset, "Local\\UltronScreenLauncherShow");
            if (!created)
            {
                showEvt.Set();   // already open: bring that window up instead
                return;
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            bool hidden = args.Any(a => a.Equals("--watchdog", StringComparison.OrdinalIgnoreCase));
            Application.Run(new MainForm(hidden, showEvt));
            GC.KeepAlive(one);
        }
    }

    class MainForm : Form
    {
        // ---- paths --------------------------------------------------------
        static readonly string Dir = FindAppDir();
        static readonly string ConfigPath = Path.Combine(Dir, "config.json");
        static readonly string StatusPath = Path.Combine(Dir, "logs", "status.json");
        static readonly string ShotPath = Path.Combine(Dir, "logs", "current.png");
        static readonly string AppLog = Path.Combine(Dir, "logs", "ultron-screen.log");
        static readonly string MyLog = Path.Combine(Dir, "logs", "launcher.log");
        static readonly string StopFlag = Path.Combine(Dir, "stop.flag");
        static readonly string UserPics = Path.Combine(Dir, "assets", "user");
        const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
        const string RunName = "UltronScreen";

        static string FindAppDir()
        {
            // launcher.exe sits next to app.py (or in a launcher\ subfolder)
            var d = Path.GetDirectoryName(typeof(Program).Assembly.Location);
            for (int i = 0; i < 3 && d != null; i++)
            {
                if (File.Exists(Path.Combine(d, "app.py"))) return d;
                d = Path.GetDirectoryName(d);
            }
            return AppDomain.CurrentDomain.BaseDirectory;
        }

        // ---- UI -------------------------------------------------------------
        Label lblStatus, lblDetail, lblPic, lblGamePic;
        PictureBox preview;
        ComboBox cboMode, cboFit;
        CheckBox chkStats, chkAutofix, chkStartup;
        TextBox txtTitle, txtLog;
        TrackBar trkBright;
        Label lblBright;
        Button btnStart, btnStop, btnRestart, btnFix;
        NotifyIcon tray;
        System.Windows.Forms.Timer timer;

        readonly bool startHidden;
        bool reallyExit, loadingUi, userStopped, fixing;
        DateTime lastShot = DateTime.MinValue, connectingSince = DateTime.MinValue, lastFix = DateTime.MinValue;
        DateTime downSince = DateTime.MinValue;
        readonly List<DateTime> recentFixes = new List<DateTime>();
        string lastState = "";

        public MainForm(bool hidden, EventWaitHandle showEvt)
        {
            startHidden = hidden;
            Text = "Porthole";
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
            Font = new Font("Segoe UI", 9.5f);
            ClientSize = new Size(800, 640);
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BuildUi();
            LoadConfigIntoUi();

            tray = new NotifyIcon { Icon = Icon ?? SystemIcons.Application, Text = "Porthole", Visible = true };
            var menu = new ContextMenuStrip();
            menu.Items.Add("Open", null, (s, e) => ShowMe());
            menu.Items.Add("Restart screen", null, (s, e) => RunFix("restart requested", false));
            menu.Items.Add("Fix && restart", null, (s, e) => RunFix("fix requested", true));
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("Quit launcher (screen keeps running)", null, (s, e) => { reallyExit = true; Close(); });
            tray.ContextMenuStrip = menu;
            tray.DoubleClick += (s, e) => ShowMe();

            var t = new Thread(() => { while (true) { showEvt.WaitOne(); try { BeginInvoke((Action)ShowMe); } catch { } } });
            t.IsBackground = true;
            t.Start();

            timer = new System.Windows.Forms.Timer { Interval = 3000 };
            timer.Tick += (s, e) => Tick();
            timer.Start();
            Log("launcher started" + (hidden ? " (watchdog, from login)" : ""));
            Tick();
        }

        protected override void SetVisibleCore(bool value)
        {
            if (startHidden && !IsHandleCreated) { CreateHandle(); value = false; }
            base.SetVisibleCore(value);
        }

        void ShowMe()
        {
            Show();
            WindowState = FormWindowState.Normal;
            Activate();
            Tick();
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (!reallyExit && e.CloseReason == CloseReason.UserClosing)
            {
                e.Cancel = true;   // keep watching from the tray
                Hide();
                tray.ShowBalloonTip(2500, "Porthole", "Still watching the screen from here (tray). Right-click the icon to quit.", ToolTipIcon.Info);
                return;
            }
            tray.Visible = false;
            base.OnFormClosing(e);
        }

        void BuildUi()
        {
            var bg = Color.FromArgb(18, 18, 24);
            BackColor = bg;
            ForeColor = Color.Gainsboro;

            preview = new PictureBox
            {
                Location = new Point(16, 16), Size = new Size(240, 360),
                SizeMode = PictureBoxSizeMode.Zoom, BackColor = Color.Black, BorderStyle = BorderStyle.FixedSingle
            };
            Controls.Add(preview);
            Controls.Add(new Label { Text = "What the screen shows (updates every 5 s)", Location = new Point(16, 380), AutoSize = true, ForeColor = Color.Gray });

            lblStatus = new Label { Location = new Point(276, 14), Size = new Size(510, 34), Font = new Font("Segoe UI Semibold", 16f), Text = "..." };
            lblDetail = new Label { Location = new Point(278, 50), Size = new Size(510, 22), ForeColor = Color.Silver };
            Controls.Add(lblStatus);
            Controls.Add(lblDetail);

            btnStart = Btn("Start", 278, 80, (s, e) => { userStopped = false; RunFix("start requested", false); });
            btnStop = Btn("Stop", 398, 80, (s, e) => StopApp());
            btnRestart = Btn("Restart", 518, 80, (s, e) => { userStopped = false; RunFix("restart requested", false); });
            btnFix = Btn("Fix && restart", 638, 80, (s, e) => { userStopped = false; RunFix("fix requested", true); });
            btnFix.Width = 146;

            // picture box
            var g = new GroupBox { Text = "Picture", Location = new Point(276, 124), Size = new Size(510, 210), ForeColor = Color.Gainsboro };
            Controls.Add(g);
            g.Controls.Add(new Label { Text = "Show:", Location = new Point(12, 28), AutoSize = true });
            cboMode = new ComboBox { Location = new Point(70, 24), Width = 280, DropDownStyle = ComboBoxStyle.DropDownList };
            cboMode.Items.AddRange(new object[] { "Auto (Ultron, gaming theme when gaming)", "Always Ultron", "Always gaming theme", "My picture", "My custom skin" });
            cboMode.SelectedIndexChanged += (s, e) => SaveUi();
            g.Controls.Add(cboMode);
            var bCust = new Button { Text = "Customizer...", Location = new Point(360, 22), Size = new Size(140, 28), FlatStyle = FlatStyle.System };
            bCust.Click += (s, e) => OpenCustomizer();
            g.Controls.Add(bCust);

            var b1 = new Button { Text = "Choose my picture...", Location = new Point(12, 60), Size = new Size(170, 30), FlatStyle = FlatStyle.System };
            b1.Click += (s, e) => PickPicture("picture");
            g.Controls.Add(b1);
            lblPic = new Label { Location = new Point(190, 66), Size = new Size(310, 22), ForeColor = Color.Silver };
            g.Controls.Add(lblPic);

            g.Controls.Add(new Label { Text = "Fit:", Location = new Point(12, 102), AutoSize = true });
            cboFit = new ComboBox { Location = new Point(50, 98), Width = 210, DropDownStyle = ComboBoxStyle.DropDownList };
            cboFit.Items.AddRange(new object[] { "Fill screen (crop edges)", "Whole picture (black bars)", "Stretch" });
            cboFit.SelectedIndexChanged += (s, e) => SaveUi();
            g.Controls.Add(cboFit);
            chkStats = new CheckBox { Text = "Clock + stats strip", Location = new Point(280, 100), AutoSize = true };
            chkStats.CheckedChanged += (s, e) => SaveUi();
            g.Controls.Add(chkStats);

            var b2 = new Button { Text = "Gaming picture...", Location = new Point(12, 134), Size = new Size(170, 30), FlatStyle = FlatStyle.System };
            b2.Click += (s, e) => PickPicture("gaming_picture");
            g.Controls.Add(b2);
            var b3 = new Button { Text = "Default logo", Location = new Point(190, 134), Size = new Size(100, 30), FlatStyle = FlatStyle.System };
            b3.Click += (s, e) => { SetConfig(c => c["gaming_picture"] = ""); LoadConfigIntoUi(); Log("gaming picture: default logo"); };
            g.Controls.Add(b3);
            lblGamePic = new Label { Location = new Point(298, 140), Size = new Size(205, 22), ForeColor = Color.Silver };
            g.Controls.Add(lblGamePic);
            g.Controls.Add(new Label { Text = "Gaming title:", Location = new Point(12, 176), AutoSize = true });
            txtTitle = new TextBox { Location = new Point(100, 172), Width = 250 };
            txtTitle.Leave += (s, e) => SaveUi();
            txtTitle.KeyDown += (s, e) => { if (e.KeyCode == Keys.Enter) { SaveUi(); e.SuppressKeyPress = true; } };
            g.Controls.Add(txtTitle);
            var bSkin = new Button { Text = "Custom skin file...", Location = new Point(360, 170), Size = new Size(140, 28), FlatStyle = FlatStyle.System };
            bSkin.Click += (s, e) => PickSkin();
            g.Controls.Add(bSkin);

            // brightness + options
            Controls.Add(new Label { Text = "Brightness", Location = new Point(278, 350), AutoSize = true });
            trkBright = new TrackBar { Location = new Point(360, 342), Width = 340, Minimum = 5, Maximum = 100, TickFrequency = 10 };
            lblBright = new Label { Location = new Point(706, 350), AutoSize = true };
            trkBright.ValueChanged += (s, e) => lblBright.Text = trkBright.Value + "%";
            trkBright.MouseUp += (s, e) => SaveUi();
            trkBright.KeyUp += (s, e) => SaveUi();
            Controls.Add(trkBright);
            Controls.Add(lblBright);

            chkAutofix = new CheckBox { Text = "Auto-fix: restart the screen app if it stops or freezes", Location = new Point(278, 392), AutoSize = true, Checked = true };
            chkAutofix.CheckedChanged += (s, e) => { if (!loadingUi) { SetConfig(c => c["launcher_autofix"] = chkAutofix.Checked); Log("auto-fix " + (chkAutofix.Checked ? "on" : "off")); } };
            Controls.Add(chkAutofix);
            chkStartup = new CheckBox { Text = "Start with Windows (launcher in the tray, starts the screen)", Location = new Point(278, 416), AutoSize = true };
            chkStartup.CheckedChanged += (s, e) => { if (!loadingUi) SetStartup(chkStartup.Checked); };
            Controls.Add(chkStartup);

            var openLog = new Button { Text = "Open log folder", Location = new Point(16, 404), Size = new Size(240, 30), FlatStyle = FlatStyle.System };
            openLog.Click += (s, e) => Process.Start("explorer.exe", "\"" + Path.Combine(Dir, "logs") + "\"");
            Controls.Add(openLog);

            txtLog = new TextBox
            {
                Location = new Point(16, 446), Size = new Size(770, 180), Multiline = true, ReadOnly = true,
                ScrollBars = ScrollBars.Vertical, BackColor = Color.FromArgb(10, 10, 14), ForeColor = Color.FromArgb(150, 220, 170),
                Font = new Font("Consolas", 9f), BorderStyle = BorderStyle.FixedSingle
            };
            Controls.Add(txtLog);
        }

        Button Btn(string text, int x, int y, EventHandler click)
        {
            var b = new Button { Text = text, Location = new Point(x, y), Size = new Size(112, 32), FlatStyle = FlatStyle.System };
            b.Click += click;
            Controls.Add(b);
            return b;
        }

        // ---- config.json ----------------------------------------------------
        static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
        static readonly string[] Modes = { "auto", "ultron", "gaming", "picture", "custom" };
        static readonly string[] Fits = { "fill", "fit", "stretch" };

        Dictionary<string, object> ReadConfig()
        {
            try
            {
                var d = Json.DeserializeObject(File.ReadAllText(ConfigPath)) as Dictionary<string, object>;
                if (d != null) return d;
            }
            catch (Exception ex) { Log("config.json unreadable (" + ex.Message + "), starting fresh"); }
            return new Dictionary<string, object>();
        }

        void SetConfig(Action<Dictionary<string, object>> change)
        {
            var c = ReadConfig();
            change(c);
            var tmp = ConfigPath + ".tmp";
            File.WriteAllText(tmp, PrettyJson(Json.Serialize(c)), new UTF8Encoding(false));
            if (File.Exists(ConfigPath)) File.Replace(tmp, ConfigPath, null); else File.Move(tmp, ConfigPath);
        }

        static string PrettyJson(string s)
        {
            var sb = new StringBuilder();
            int ind = 0; bool str = false;
            for (int i = 0; i < s.Length; i++)
            {
                char ch = s[i];
                if (ch == '"' && (i == 0 || s[i - 1] != '\\' || (i > 1 && s[i - 2] == '\\'))) str = !str;
                if (str) { sb.Append(ch); continue; }
                if (ch == '{' || ch == '[') { sb.Append(ch).Append('\n').Append(' ', (++ind) * 2); }
                else if (ch == '}' || ch == ']') { sb.Append('\n').Append(' ', (--ind) * 2).Append(ch); }
                else if (ch == ',') { sb.Append(ch).Append('\n').Append(' ', ind * 2); }
                else if (ch == ':') sb.Append(": ");
                else sb.Append(ch);
            }
            return sb.ToString();
        }

        static string Str(Dictionary<string, object> c, string k, string def)
        {
            object v; return c.TryGetValue(k, out v) && v != null ? v.ToString() : def;
        }

        void LoadConfigIntoUi()
        {
            loadingUi = true;
            var c = ReadConfig();
            cboMode.SelectedIndex = Math.Max(0, Array.IndexOf(Modes, Str(c, "scene", "auto")));
            cboFit.SelectedIndex = Math.Max(0, Array.IndexOf(Fits, Str(c, "picture_fit", "fill")));
            chkStats.Checked = Str(c, "picture_stats", "True").ToLower() != "false";
            txtTitle.Text = Str(c, "gaming_title", "GAME ON");
            int br; if (!int.TryParse(Str(c, "brightness", "60"), out br)) br = 60;
            trkBright.Value = Math.Max(5, Math.Min(100, br));
            lblBright.Text = trkBright.Value + "%";
            var pic = Str(c, "picture", "");
            lblPic.Text = pic == "" ? "(none chosen yet)" : Path.GetFileName(pic);
            var gp = Str(c, "gaming_picture", "");
            lblGamePic.Text = gp == "" ? "(default logo)" : Path.GetFileName(gp);
            chkAutofix.Checked = Str(c, "launcher_autofix", "True").ToLower() != "false";
            chkStartup.Checked = StartupEnabled();
            loadingUi = false;
        }

        void SaveUi()
        {
            if (loadingUi) return;
            try
            {
                SetConfig(c =>
                {
                    c["scene"] = Modes[Math.Max(0, cboMode.SelectedIndex)];
                    c["picture_fit"] = Fits[Math.Max(0, cboFit.SelectedIndex)];
                    c["picture_stats"] = chkStats.Checked;
                    c["gaming_title"] = txtTitle.Text;
                    c["brightness"] = trkBright.Value;
                });
                if (cboMode.SelectedIndex == 3 && lblPic.Text.StartsWith("(")) PickPicture("picture");
            }
            catch (Exception ex) { Log("could not save settings: " + ex.Message); }
        }

        void PickPicture(string key)
        {
            using (var dlg = new OpenFileDialog
            {
                Title = key == "picture" ? "Choose a picture for the screen" : "Choose a picture for the gaming theme",
                Filter = "Pictures|*.png;*.jpg;*.jpeg;*.bmp;*.gif;*.webp|All files|*.*"
            })
            {
                if (dlg.ShowDialog(this) != DialogResult.OK) return;
                try
                {
                    // keep a copy in assets\user so the screen still works if the original moves
                    Directory.CreateDirectory(UserPics);
                    var dest = Path.Combine(UserPics, Path.GetFileName(dlg.FileName));
                    if (!string.Equals(Path.GetFullPath(dlg.FileName), Path.GetFullPath(dest), StringComparison.OrdinalIgnoreCase))
                        File.Copy(dlg.FileName, dest, true);
                    var rel = "assets\\user\\" + Path.GetFileName(dest);
                    SetConfig(c =>
                    {
                        c[key] = rel;
                        if (key == "picture") c["scene"] = "picture";
                    });
                    LoadConfigIntoUi();
                    try { using (var img = Image.FromFile(dest)) { SetPreview(new Bitmap(img)); } } catch { }
                    lastShot = DateTime.Now.AddSeconds(4);  // keep the chosen picture visible a moment
                    Log((key == "picture" ? "my picture" : "gaming picture") + ": " + Path.GetFileName(dest));
                    if (!AppRunning() && !fixing) RunFix("start after picture change", false);
                }
                catch (Exception ex) { Log("could not use that picture: " + ex.Message); }
            }
        }

        void OpenCustomizer()
        {
            var port = Str(ReadConfig(), "customizer_port", "18850");
            if (!AppRunning()) Log("the screen app isn't running: start it first, then the customizer can send skins to it");
            try { Process.Start("http://127.0.0.1:" + port + "/"); }
            catch (Exception ex) { Log("could not open the browser: " + ex.Message); }
        }

        void PickSkin()
        {
            using (var dlg = new OpenFileDialog
            {
                Title = "Choose a Porthole skin (made in the customizer)",
                Filter = "Porthole skins|*.json|All files|*.*"
            })
            {
                if (dlg.ShowDialog(this) != DialogResult.OK) return;
                try
                {
                    var text = File.ReadAllText(dlg.FileName);
                    var d = Json.DeserializeObject(text) as Dictionary<string, object>;
                    if (d == null || !d.ContainsKey("widgets")) { Log("that file isn't a Porthole skin"); return; }
                    Directory.CreateDirectory(UserPics);
                    File.WriteAllText(Path.Combine(UserPics, "skin.json"), text, new UTF8Encoding(false));
                    SetConfig(c => { c["skin"] = "assets/user/skin.json"; c["scene"] = "custom"; });
                    LoadConfigIntoUi();
                    Log("custom skin: " + Path.GetFileName(dlg.FileName));
                    if (!AppRunning() && !fixing) RunFix("start after skin change", false);
                }
                catch (Exception ex) { Log("could not use that skin: " + ex.Message); }
            }
        }

        // ---- startup ------------------------------------------------------------
        bool StartupEnabled()
        {
            using (var k = Registry.CurrentUser.OpenSubKey(RunKey))
                return k != null && k.GetValue(RunName) != null;
        }

        void SetStartup(bool on)
        {
            try
            {
                using (var k = Registry.CurrentUser.CreateSubKey(RunKey))
                {
                    if (on) k.SetValue(RunName, "\"" + Application.ExecutablePath + "\" --watchdog");
                    else k.DeleteValue(RunName, false);
                }
                // the old shortcut started app.py directly; the launcher does that now
                var lnk = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Startup), "Ultron Screen.lnk");
                if (on && File.Exists(lnk)) { File.Delete(lnk); Log("removed old Startup shortcut (launcher starts the screen now)"); }
                Log("start with Windows " + (on ? "on" : "off"));
            }
            catch (Exception ex) { Log("could not change startup: " + ex.Message); }
        }

        // ---- status ----------------------------------------------------------
        static bool AppRunning()
        {
            Mutex m;
            try
            {
                if (Mutex.TryOpenExisting("Global\\UltronScreenApp", out m)) { m.Dispose(); return true; }
                return false;
            }
            catch (UnauthorizedAccessException) { return true; }
        }

        class Status { public int Pid; public double Age = 1e9; public string Phase = "", Scene = "", Port = ""; public bool Connected; public double Fps; }

        static Status ReadStatus()
        {
            var s = new Status();
            try
            {
                string txt;
                using (var fs = new FileStream(StatusPath, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                using (var r = new StreamReader(fs)) txt = r.ReadToEnd();
                var d = (Dictionary<string, object>)Json.DeserializeObject(txt);
                double t = Convert.ToDouble(d["t"]);
                s.Age = (DateTime.UtcNow - new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc)).TotalSeconds - t;
                s.Pid = Convert.ToInt32(d["pid"]);
                s.Phase = Str(d, "phase", "");
                s.Scene = Str(d, "scene", "");
                s.Port = Str(d, "port", "");
                s.Connected = Str(d, "connected", "False").ToLower() == "true";
                s.Fps = Convert.ToDouble(d.ContainsKey("fps") ? d["fps"] : 0);
            }
            catch { }
            return s;
        }

        void Tick()
        {
            bool running = AppRunning();
            var st = ReadStatus();
            string state, detail;
            Color col;

            if (!running) { state = userStopped ? "Stopped" : "Not running"; col = userStopped ? Color.Silver : Color.Tomato; detail = userStopped ? "Stopped by you. Press Start to bring it back." : "The screen app is not running."; }
            else if (st.Phase == "connecting" && st.Age < 180) { state = "Connecting to the screen..."; col = Color.Goldenrod; detail = "Resetting the screen / waiting for it on USB."; }
            else if (st.Age > 45) { state = "Frozen"; col = Color.Tomato; detail = string.Format("No heartbeat for {0:0} s.", Math.Min(st.Age, 99999)); }
            else { state = "Running"; col = Color.MediumSeaGreen; detail = string.Format("{0}  -  {1} scene  -  {2} fps", st.Port, st.Scene, st.Fps > 0 ? st.Fps.ToString("0.0") : "measuring"); }
            if (fixing) { state = "Fixing..."; col = Color.Goldenrod; }

            lblStatus.Text = state;
            lblStatus.ForeColor = col;
            lblDetail.Text = detail;
            tray.Text = "Porthole: " + state;
            btnStart.Enabled = !running && !fixing;
            btnStop.Enabled = running && !fixing;
            btnRestart.Enabled = btnFix.Enabled = !fixing;
            if (state != lastState) { lastState = state; }

            // connecting for too long = screen not answering
            if (running && st.Phase == "connecting" && st.Age < 180)
            { if (connectingSince == DateTime.MinValue) connectingSince = DateTime.Now; }
            else connectingSince = DateTime.MinValue;

            // ---- watchdog ----
            if (chkAutofix.Checked && !userStopped && !fixing)
            {
                string problem = null;
                if (!running)
                {
                    if (downSince == DateTime.MinValue) downSince = DateTime.Now;
                    if ((DateTime.Now - downSince).TotalSeconds >= 5) problem = "screen app not running";
                }
                else
                {
                    downSince = DateTime.MinValue;
                    if (st.Age > 45 && st.Phase != "connecting") problem = string.Format("screen app frozen (no heartbeat for {0:0} s)", st.Age);
                    else if (st.Age > 180) problem = "screen app stuck while connecting";
                    else if (connectingSince != DateTime.MinValue && (DateTime.Now - connectingSince).TotalSeconds > 120) problem = "screen not answering for 2 minutes";
                }
                if (problem != null) AutoFix(problem);
            }

            if (Visible) { RefreshPreview(); RefreshLogView(); }
        }

        void AutoFix(string problem)
        {
            recentFixes.RemoveAll(t => (DateTime.Now - t).TotalMinutes > 15);
            double wait = recentFixes.Count >= 4 ? 300 : 30;   // back off if it keeps failing
            if ((DateTime.Now - lastFix).TotalSeconds < wait) return;
            if (recentFixes.Count == 4)
                tray.ShowBalloonTip(8000, "Porthole", "The screen keeps failing. Try unplugging and replugging its USB cable. I'll keep retrying every 5 minutes.", ToolTipIcon.Warning);
            recentFixes.Add(DateTime.Now);
            RunFix("auto-fix: " + problem, true);
        }

        // ---- fixing / starting ----------------------------------------------
        void RunFix(string why, bool deep)
        {
            if (fixing) return;
            fixing = true;
            lastFix = DateTime.Now;
            Log(why);
            Tick();
            var th = new Thread(() =>
            {
                try { DoFix(deep); }
                catch (Exception ex) { Log("fix failed: " + ex.Message); }
                finally
                {
                    fixing = false;
                    connectingSince = DateTime.MinValue;
                    downSince = DateTime.MinValue;
                    try { BeginInvoke((Action)Tick); } catch { }
                }
            });
            th.IsBackground = true;
            th.Start();
        }

        void DoFix(bool deep)
        {
            // 1. stop the app cleanly (it finishes the picture it is sending)
            if (AppRunning())
            {
                Log("  stopping the screen app...");
                try { File.WriteAllText(StopFlag, ""); } catch { }
                if (!WaitFor(() => !AppRunning(), 10))
                {
                    var st = ReadStatus();
                    Log("  it did not stop by itself; ending it (pid " + st.Pid + ")");
                    KillPid(st.Pid);
                    if (!WaitFor(() => !AppRunning(), 5)) Log("  warning: something still holds the app lock");
                }
            }
            try { File.Delete(StopFlag); } catch { }

            if (deep)
            {
                // 2. the old vendor app grabs COM3
                foreach (var p in Process.GetProcessesByName("UsbMonitor"))
                {
                    Log("  closing old UsbMonitor app (it blocks the screen)");
                    try { p.Kill(); p.WaitForExit(3000); } catch (Exception ex) { Log("  could not close it: " + ex.Message); }
                }
                // 3. python packages
                var py = FindPython(false);
                if (Run(py, "-c \"import serial, PIL, numpy, psutil\"", 90) != 0)
                {
                    var why = lastRunErr.Split('\n').LastOrDefault() ?? "";
                    Log("  python check failed (" + py + "): " + why.Trim());
                    Log("  installing python packages (can take a minute)...");
                    int rc = Run(py, "-m pip install -r \"" + Path.Combine(Dir, "requirements.txt") + "\"", 600);
                    Log(rc == 0 ? "  packages installed" : "  pip install failed (code " + rc + ")");
                }
                // 4. is the screen on USB?
                if (!ScreenOnUsb())
                {
                    Log("  the screen is not on USB. Trying a device rescan...");
                    Run("pnputil.exe", "/scan-devices", 30);
                    if (!WaitFor(ScreenOnUsb, 8))
                    {
                        Log("  still not found: unplug the screen's USB cable, wait 3 s, plug it back in.");
                        try { BeginInvoke((Action)(() => tray.ShowBalloonTip(8000, "Porthole", "Screen not found on USB. Unplug its cable, wait 3 seconds, plug it back in. The app will pick it up.", ToolTipIcon.Warning))); } catch { }
                    }
                }
            }

            // 5. start (the app resets the screen itself, which also clears a scrambled picture)
            var pyw = FindPython(true);
            Log("  starting the screen app...");
            try
            {
                Process.Start(new ProcessStartInfo(pyw, "\"" + Path.Combine(Dir, "app.py") + "\"")
                {
                    WorkingDirectory = Dir, UseShellExecute = false, CreateNoWindow = true
                });
            }
            catch (Exception ex) { Log("  could not start python (" + pyw + "): " + ex.Message); return; }

            if (WaitFor(() => { var s = ReadStatus(); return AppRunning() && s.Age < 10 && s.Connected; }, 45))
                Log("  OK: screen is running");
            else if (AppRunning())
                Log("  app is running but the screen has not answered yet (it keeps retrying)");
            else
            {
                Log("  the app exited right away. Last lines of its log:");
                foreach (var l in Tail(AppLog, 6)) Log("    " + l);
            }
        }

        void StopApp()
        {
            userStopped = true;
            if (!AppRunning()) { Log("already stopped"); return; }
            fixing = true;
            Log("stopping the screen app (watchdog paused until you press Start)");
            Tick();
            var th = new Thread(() =>
            {
                try { File.WriteAllText(StopFlag, ""); } catch { }
                if (!WaitFor(() => !AppRunning(), 10)) { KillPid(ReadStatus().Pid); Log("  had to end it"); }
                try { File.Delete(StopFlag); } catch { }
                Log("  stopped");
                fixing = false;
                try { BeginInvoke((Action)Tick); } catch { }
            });
            th.IsBackground = true;
            th.Start();
        }

        static void KillPid(int pid)
        {
            if (pid <= 0) return;
            try
            {
                var p = Process.GetProcessById(pid);
                if (p.ProcessName.StartsWith("python", StringComparison.OrdinalIgnoreCase)) { p.Kill(); p.WaitForExit(3000); }
            }
            catch { }
        }

        static bool ScreenOnUsb()
        {
            // the screen's driver lists it here while it is plugged in (fast, no WMI)
            try
            {
                using (var k = Registry.LocalMachine.OpenSubKey(@"HARDWARE\DEVICEMAP\SERIALCOMM"))
                {
                    if (k == null) return false;
                    foreach (var n in k.GetValueNames())
                        if (n.IndexOf("USBSER", StringComparison.OrdinalIgnoreCase) >= 0) return true;
                }
            }
            catch { }
            return false;
        }

        static string FindPython(bool windowless)
        {
            string exe = windowless ? "pythonw.exe" : "python.exe";
            foreach (var p in (Environment.GetEnvironmentVariable("PATH") ?? "").Split(';'))
            {
                try
                {
                    var f = Path.Combine(p.Trim(), exe);
                    if (p.Trim() != "" && File.Exists(f) && !f.ToLower().Contains("windowsapps")) return f;
                }
                catch { }
            }
            var fb = Path.Combine(@"C:\Python313", exe);
            return File.Exists(fb) ? fb : exe;
        }

        static string lastRunErr = "";
        static int Run(string exe, string args, int timeoutS)
        {
            var err = new StringBuilder();
            try
            {
                using (var p = Process.Start(new ProcessStartInfo(exe, args)
                {
                    UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = Dir,
                    RedirectStandardOutput = true, RedirectStandardError = true
                }))
                {
                    p.OutputDataReceived += (s, e) => { };
                    p.ErrorDataReceived += (s, e) => { if (e.Data != null) lock (err) err.AppendLine(e.Data); };
                    p.BeginOutputReadLine(); p.BeginErrorReadLine();
                    if (!p.WaitForExit(timeoutS * 1000)) { try { p.Kill(); } catch { } lastRunErr = "timed out"; return -1; }
                    p.WaitForExit();
                    lock (err) lastRunErr = err.ToString().Trim();
                    return p.ExitCode;
                }
            }
            catch (Exception ex) { lastRunErr = ex.Message; return -2; }
        }

        static bool WaitFor(Func<bool> cond, int seconds)
        {
            var end = DateTime.Now.AddSeconds(seconds);
            while (DateTime.Now < end) { if (cond()) return true; Thread.Sleep(500); }
            return cond();
        }

        // ---- preview + logs ------------------------------------------------------
        void RefreshPreview()
        {
            try
            {
                if (!File.Exists(ShotPath)) return;
                var m = File.GetLastWriteTime(ShotPath);
                if (m <= lastShot) return;
                lastShot = m;
                var bytes = File.ReadAllBytes(ShotPath);
                using (var ms = new MemoryStream(bytes))
                using (var img = Image.FromStream(ms)) SetPreview(new Bitmap(img));
            }
            catch { }
        }

        void SetPreview(Bitmap bmp)
        {
            var old = preview.Image;
            preview.Image = bmp;
            if (old != null) old.Dispose();
        }

        string lastLogText = "";
        void RefreshLogView()
        {
            var lines = new List<string>();
            lines.Add("---- launcher ----");
            lines.AddRange(Tail(MyLog, 12));
            lines.Add("---- screen app ----");
            lines.AddRange(Tail(AppLog, 8));
            var text = string.Join("\r\n", lines);
            if (text == lastLogText) return;
            lastLogText = text;
            txtLog.Text = text;
            txtLog.SelectionStart = txtLog.TextLength;
            txtLog.ScrollToCaret();
        }

        static IEnumerable<string> Tail(string path, int n)
        {
            try
            {
                using (var fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                {
                    long start = Math.Max(0, fs.Length - 8192);
                    fs.Seek(start, SeekOrigin.Begin);
                    using (var r = new StreamReader(fs))
                    {
                        var all = r.ReadToEnd().Split(new[] { "\r\n", "\n" }, StringSplitOptions.RemoveEmptyEntries);
                        return all.Skip(Math.Max(0, all.Length - n)).ToArray();
                    }
                }
            }
            catch { return new string[0]; }
        }

        static readonly object logLock = new object();
        void Log(string msg)
        {
            var line = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "  " + msg;
            lock (logLock)
            {
                try
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(MyLog));
                    var fi = new FileInfo(MyLog);
                    if (fi.Exists && fi.Length > 500000) File.Copy(MyLog, MyLog + ".1", true);
                    if (fi.Exists && fi.Length > 500000) File.WriteAllText(MyLog, "");
                    File.AppendAllText(MyLog, line + "\r\n");
                }
                catch { }
            }
            try { if (IsHandleCreated) BeginInvoke((Action)(() => { if (Visible) RefreshLogView(); })); } catch { }
        }
    }
}
