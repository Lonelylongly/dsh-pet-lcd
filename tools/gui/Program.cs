using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

namespace DshPetLcd.Gui
{
    internal static class Program
    {
        [STAThread]
        private static void Main(string[] args)
        {
            bool startHidden = false;
            foreach (string arg in args)
                if (string.Equals(arg, "--tray", StringComparison.OrdinalIgnoreCase)) startHidden = true;
            bool createdNew;
            using (Mutex onlyOne = new Mutex(true, @"Local\DshPetLcdGuiSingleInstance", out createdNew))
            {
                if (!createdNew)
                {
                    bool signaled = false;
                    try
                    {
                        using (EventWaitHandle showEvent = EventWaitHandle.OpenExisting(@"Local\DshPetLcdShowWindow"))
                        {
                            showEvent.Set();
                            signaled = true;
                        }
                    }
                    catch { }
                    if (!signaled)
                        MessageBox.Show("桌宠水冷屏已经在运行了。\n\n请双击右下角托盘图标或从托盘菜单选择「打开控制窗口」。", "桌宠水冷屏", MessageBoxButtons.OK, MessageBoxIcon.Information);
                    return;
                }
                GC.KeepAlive(onlyOne);
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Application.Run(new MainForm(startHidden));
            }
        }
    }

    public class MainForm : Form
    {
        private readonly string _dataDir;
        private readonly string _stateFile;
        private readonly string _statusFile;
        private readonly string _stopFile;
        private readonly string _logFile;
        private string _scriptPath;

        private readonly Color _bg = Color.FromArgb(7, 20, 36);
        private readonly Color _card = Color.FromArgb(13, 35, 60);
        private readonly Color _cyan = Color.FromArgb(89, 200, 255);
        private readonly Color _text = Color.FromArgb(232, 244, 252);
        private readonly Color _muted = Color.FromArgb(137, 168, 190);
        private readonly Color _green = Color.FromArgb(71, 224, 168);
        private readonly Color _amber = Color.FromArgb(255, 196, 87);
        private readonly Color _red = Color.FromArgb(255, 108, 122);

        private Label _statusTitle;
        private Label _statusSub;
        private Label _petState;
        private Label _hint;
        private Label _dot;
        private Button _btnStart;
        private Button _btnStop;
        private LinkLabel _logLink;
        private ToolTip _tip;
        private System.Windows.Forms.Timer _timer;
        private NotifyIcon _notifyIcon;
        private ContextMenuStrip _trayMenu;
        private ToolStripMenuItem _trayStart;
        private ToolStripMenuItem _trayStop;
        private CheckBox _chkTray;
        private CheckBox _chkAutoStart;
        private string _trayPrefFile;
        private bool _minimizeToTray = true;
        private bool _trayBalloonShown = false;
        private bool _startHidden = false;
        private bool _autoStartBusy = false;
        private EventWaitHandle _showEvent;
        private Thread _showWaiter;
        private bool _showThreadStop = false;
        private const string AutoStartTaskName = "DSH-Pet-LCD-AutoStart";

        private string _rawState = "stopped";
        private string _detail = "";
        private int _statusPid = 0;
        private bool _startRequested = false;
        private bool _stopRequested = false;
        private DateTime _requestAt = DateTime.MinValue;
        private bool _pendingClose = false;
        private bool _allowClose = false;
        private bool _stopWritten = false;

        public MainForm(bool startHidden)
        {
            _startHidden = startHidden;
            string home = Environment.GetEnvironmentVariable("DSH_HOME");
            if (string.IsNullOrEmpty(home))
            {
                string profile = Environment.GetEnvironmentVariable("USERPROFILE");
                if (string.IsNullOrEmpty(profile))
                    profile = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                home = Path.Combine(profile, ".dsh");
            }
            _dataDir = Path.Combine(home, "dsh-pet-lcd");
            _stateFile = Path.Combine(_dataDir, "state.json");
            _statusFile = Path.Combine(_dataDir, "lcd_mode_status.json");
            _stopFile = Path.Combine(_dataDir, "stop");
            _logFile = Path.Combine(_dataDir, "lcd_mode.log");
            _scriptPath = FindScript(AppDomain.CurrentDomain.BaseDirectory);
            _trayPrefFile = Path.Combine(_dataDir, "minimize_to_tray.txt");
            try
            {
                if (File.Exists(_trayPrefFile)) _minimizeToTray = ReadShared(_trayPrefFile).Trim() != "0";
            }
            catch { }

            InitializeUi();
            InitializeTray();
            try
            {
                _showEvent = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\DshPetLcdShowWindow");
                _showWaiter = new Thread(delegate()
                {
                    while (true)
                    {
                        try { _showEvent.WaitOne(); } catch { break; }
                        if (_showThreadStop || IsDisposed) break;
                        try { BeginInvoke(new Action(RestoreFromTray)); } catch { break; }
                    }
                });
                _showWaiter.IsBackground = true;
                _showWaiter.Start();
            }
            catch { }
            try
            {
                _autoStartBusy = true;
                _chkAutoStart.Checked = AutoStartTaskExists();
            }
            catch { }
            finally { _autoStartBusy = false; }
            _timer = new System.Windows.Forms.Timer();
            _timer.Interval = 500;
            _timer.Tick += OnTick;
            _timer.Start();
            OnTick(null, EventArgs.Empty);
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            if (_startHidden) BeginInvoke(new Action(HideToTray));
        }

        private static string FindScript(string baseDir)
        {
            string[] rels = new string[] { "lcd_mode.ps1", @"tools\lcd_mode.ps1", @"dsh-pet-lcd\tools\lcd_mode.ps1", @"..\tools\lcd_mode.ps1" };
            foreach (string rel in rels)
            {
                string p = Path.GetFullPath(Path.Combine(baseDir, rel));
                if (File.Exists(p)) return p;
            }
            return null;
        }

        private void InitializeUi()
        {
            this.Text = "桌宠水冷屏 · DSH Pet LCD";
            this.BackColor = _bg;
            this.ForeColor = _text;
            this.Font = new Font("Microsoft YaHei UI", 9F);
            this.ClientSize = new Size(448, 382);
            this.FormBorderStyle = FormBorderStyle.FixedSingle;
            this.MaximizeBox = false;
            this.StartPosition = FormStartPosition.CenterScreen;
            this.AutoScaleMode = AutoScaleMode.Dpi;
            this.AutoScaleDimensions = new SizeF(96F, 96F);
            try { this.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }

            Panel top = new Panel();
            top.BackColor = Color.FromArgb(30, 130, 190);
            top.SetBounds(0, 0, 448, 3);
            this.Controls.Add(top);

            PictureBox pic = new PictureBox();
            pic.SetBounds(24, 20, 56, 56);
            pic.SizeMode = PictureBoxSizeMode.Zoom;
            try
            {
                Icon ic = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
                if (ic != null) pic.Image = ic.ToBitmap();
            }
            catch { }
            this.Controls.Add(pic);

            Label title = new Label();
            title.Text = "桌宠水冷屏";
            title.Font = new Font("Microsoft YaHei UI", 20F, FontStyle.Bold);
            title.ForeColor = _text;
            title.AutoSize = true;
            title.Location = new Point(94, 17);
            this.Controls.Add(title);

            Label sub = new Label();
            sub.Text = "DSH PET  ·  HYDROSHIFT LCD 480×480";
            sub.Font = new Font("Segoe UI", 8.5F, FontStyle.Bold);
            sub.ForeColor = Color.FromArgb(104, 190, 232);
            sub.AutoSize = true;
            sub.Location = new Point(97, 53);
            this.Controls.Add(sub);

            Panel card = new Panel();
            card.BackColor = _card;
            card.SetBounds(24, 92, 400, 82);
            this.Controls.Add(card);

            _dot = new Label();
            _dot.Text = "●";
            _dot.Font = new Font("Microsoft YaHei UI", 16F, FontStyle.Bold);
            _dot.ForeColor = _muted;
            _dot.BackColor = Color.Transparent;
            _dot.AutoSize = true;
            _dot.Location = new Point(11, 16);
            card.Controls.Add(_dot);

            _statusTitle = new Label();
            _statusTitle.Font = new Font("Microsoft YaHei UI", 14F, FontStyle.Bold);
            _statusTitle.ForeColor = _text;
            _statusTitle.BackColor = Color.Transparent;
            _statusTitle.AutoSize = true;
            _statusTitle.Location = new Point(38, 9);
            card.Controls.Add(_statusTitle);

            _statusSub = new Label();
            _statusSub.Font = new Font("Microsoft YaHei UI", 8.5F);
            _statusSub.ForeColor = _muted;
            _statusSub.BackColor = Color.Transparent;
            _statusSub.AutoSize = false;
            _statusSub.Font = new Font("Microsoft YaHei UI", 8.5F);
            _statusSub.SetBounds(39, 38, 350, 20);
            _statusSub.AutoEllipsis = true;
            card.Controls.Add(_statusSub);

            _petState = new Label();
            _petState.Font = new Font("Microsoft YaHei UI", 8.5F);
            _petState.ForeColor = Color.FromArgb(120, 212, 247);
            _petState.BackColor = Color.Transparent;
            _petState.AutoSize = false;
            _petState.SetBounds(39, 57, 350, 19);
            _petState.AutoEllipsis = true;
            card.Controls.Add(_petState);

            _btnStart = new Button();
            _btnStart.Text = "开启水冷屏";
            _btnStart.Font = new Font("Microsoft YaHei UI", 12F, FontStyle.Bold);
            _btnStart.ForeColor = Color.White;
            _btnStart.BackColor = Color.FromArgb(24, 140, 200);
            _btnStart.FlatStyle = FlatStyle.Flat;
            _btnStart.FlatAppearance.BorderSize = 0;
            _btnStart.SetBounds(24, 190, 194, 48);
            _btnStart.Cursor = Cursors.Hand;
            _btnStart.Click += OnStartClick;
            _btnStart.MouseEnter += delegate { if (_btnStart.Enabled) _btnStart.BackColor = Color.FromArgb(36, 164, 224); };
            _btnStart.MouseLeave += delegate { if (_btnStart.Enabled) _btnStart.BackColor = Color.FromArgb(24, 140, 200); };
            this.Controls.Add(_btnStart);

            _btnStop = new Button();
            _btnStop.Text = "关闭并恢复 L-Connect";
            _btnStop.Font = new Font("Microsoft YaHei UI", 10.5F, FontStyle.Bold);
            _btnStop.ForeColor = Color.FromArgb(222, 240, 250);
            _btnStop.BackColor = Color.FromArgb(18, 48, 76);
            _btnStop.FlatStyle = FlatStyle.Flat;
            _btnStop.FlatAppearance.BorderSize = 1;
            _btnStop.FlatAppearance.BorderColor = Color.FromArgb(55, 110, 150);
            _btnStop.SetBounds(230, 190, 194, 48);
            _btnStop.Cursor = Cursors.Hand;
            _btnStop.Click += OnStopClick;
            _btnStop.MouseEnter += delegate { if (_btnStop.Enabled) _btnStop.BackColor = Color.FromArgb(28, 72, 106); };
            _btnStop.MouseLeave += delegate { if (_btnStop.Enabled) _btnStop.BackColor = Color.FromArgb(18, 48, 76); };
            this.Controls.Add(_btnStop);

            _hint = new Label();
            _hint.Text = "开启期间 L-Connect 服务暂停，风扇和水泵按硬件默认策略运行；\n关闭后会立即恢复 L-Connect 服务与温控曲线。";
            _hint.Font = new Font("Microsoft YaHei UI", 8F);
            _hint.ForeColor = _muted;
            _hint.AutoSize = false;
            _hint.SetBounds(24, 250, 400, 38);
            this.Controls.Add(_hint);

            _chkTray = new CheckBox();
            _chkTray.Text = "最小化时收起到系统托盘";
            _chkTray.Font = new Font("Microsoft YaHei UI", 9F);
            _chkTray.ForeColor = Color.FromArgb(190, 220, 238);
            _chkTray.BackColor = _bg;
            _chkTray.AutoSize = true;
            _chkTray.Location = new Point(24, 291);
            _chkTray.Checked = _minimizeToTray;
            _chkTray.Cursor = Cursors.Hand;
            _chkTray.CheckedChanged += OnTrayPrefChanged;
            this.Controls.Add(_chkTray);

            _chkAutoStart = new CheckBox();
            _chkAutoStart.Text = "开机自启动（登录后启动并收起到托盘）";
            _chkAutoStart.Font = new Font("Microsoft YaHei UI", 9F);
            _chkAutoStart.ForeColor = Color.FromArgb(190, 220, 238);
            _chkAutoStart.BackColor = _bg;
            _chkAutoStart.AutoSize = true;
            _chkAutoStart.Location = new Point(24, 317);
            _chkAutoStart.Cursor = Cursors.Hand;
            _chkAutoStart.CheckedChanged += OnAutoStartChanged;
            this.Controls.Add(_chkAutoStart);

            _logLink = new LinkLabel();
            _logLink.Text = "查看日志";
            _logLink.LinkColor = Color.FromArgb(104, 190, 232);
            _logLink.ActiveLinkColor = _cyan;
            _logLink.AutoSize = true;
            _logLink.Location = new Point(375, 353);
            _logLink.LinkClicked += OnLogClick;
            this.Controls.Add(_logLink);

            Label version = new Label();
            version.Text = "dsh-pet-lcd v0.1.0";
            version.Font = new Font("Segoe UI", 7.5F);
            version.ForeColor = Color.FromArgb(70, 99, 122);
            version.AutoSize = true;
            version.Location = new Point(24, 357);
            this.Controls.Add(version);

            _tip = new ToolTip();
            _tip.SetToolTip(_statusSub, "");
            _tip.SetToolTip(_chkTray, "勾选：点击窗口最小化按钮时收起到系统托盘；\n取消：按 Windows 默认方式最小化到任务栏。\n托盘图标右键可以退出程序。");
            _tip.SetToolTip(_chkAutoStart, "勾选后创建一个 Windows 计划任务：\n登录此账户时以管理员权限启动控制软件，并收起到托盘（不弹 UAC）。\n它不会自动开启水冷屏推流，需要时从托盘点「开启水冷屏」。\n取消勾选会删除该计划任务。");
        }

        private void InitializeTray()
        {
            _trayMenu = new ContextMenuStrip();
            ToolStripMenuItem open = new ToolStripMenuItem("打开控制窗口");
            open.Font = new Font(open.Font, FontStyle.Bold);
            open.Click += delegate { RestoreFromTray(); };
            _trayMenu.Items.Add(open);
            _trayMenu.Items.Add(new ToolStripSeparator());

            _trayStart = new ToolStripMenuItem("开启水冷屏");
            _trayStart.Click += delegate { RestoreFromTray(); OnStartClick(null, EventArgs.Empty); };
            _trayMenu.Items.Add(_trayStart);

            _trayStop = new ToolStripMenuItem("关闭并恢复 L-Connect");
            _trayStop.Click += delegate { RestoreFromTray(); OnStopClick(null, EventArgs.Empty); };
            _trayMenu.Items.Add(_trayStop);

            _trayMenu.Items.Add(new ToolStripSeparator());
            ToolStripMenuItem exit = new ToolStripMenuItem("退出");
            exit.Click += delegate { ExitFromTray(); };
            _trayMenu.Items.Add(exit);

            _notifyIcon = new NotifyIcon();
            _notifyIcon.Icon = this.Icon;
            _notifyIcon.Text = "桌宠水冷屏";
            _notifyIcon.ContextMenuStrip = _trayMenu;
            _notifyIcon.Visible = true;
            _notifyIcon.MouseClick += delegate(object sender, MouseEventArgs me) { if (me.Button == MouseButtons.Left) RestoreFromTray(); };
            _notifyIcon.DoubleClick += delegate { RestoreFromTray(); };
        }

        private static string ReadShared(string path)
        {
            using (FileStream fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            using (StreamReader sr = new StreamReader(fs, Encoding.UTF8, true))
                return sr.ReadToEnd();
        }

        private static string GetStr(string json, string key)
        {
            Match m = Regex.Match(json ?? "", "\"" + Regex.Escape(key) + "\"\\s*:\\s*\"((?:\\\\.|[^\"\\\\])*)\"");
            return m.Success ? m.Groups[1].Value : null;
        }

        private static int GetInt(string json, string key)
        {
            Match m = Regex.Match(json ?? "", "\"" + Regex.Escape(key) + "\"\\s*:\\s*(-?\\d+)");
            int v;
            if (m.Success && int.TryParse(m.Groups[1].Value, out v)) return v;
            return 0;
        }

        private static bool IsAlive(int pid)
        {
            if (pid <= 0) return false;
            try
            {
                using (Process p = Process.GetProcessById(pid)) return !p.HasExited;
            }
            catch { return false; }
        }

        private void OnTick(object sender, EventArgs e)
        {
            string raw = "stopped";
            string detail = "";
            int pid = 0;
            try
            {
                if (File.Exists(_statusFile))
                {
                    string j = ReadShared(_statusFile);
                    string st = GetStr(j, "state");
                    if (!string.IsNullOrEmpty(st)) raw = st;
                    detail = GetStr(j, "detail") ?? "";
                    pid = GetInt(j, "pid");
                }
            }
            catch { }

            if ((raw == "streaming" || raw == "starting") && pid > 0 && !IsAlive(pid)) raw = "stale";
            _rawState = raw;
            _detail = detail;
            _statusPid = pid;

            if (_startRequested)
            {
                if (raw == "starting" || raw == "streaming") _startRequested = false;
                else if (raw == "error" || raw == "stale") _startRequested = false;
                else if ((DateTime.Now - _requestAt).TotalSeconds > 35)
                {
                    _startRequested = false;
                    _detail = "启动超时，请点「查看日志」排查。";
                }
            }
            if (_stopRequested)
            {
                if (raw == "stopped" || raw == "error" || raw == "stale") _stopRequested = false;
            }

            if (_pendingClose)
            {
                if (raw == "streaming")
                {
                    if (!_stopWritten) { WriteStop(); _stopWritten = true; _stopRequested = true; }
                }
                else if (raw == "error" || raw == "stale" || (raw == "stopped" && !_startRequested))
                {
                    _allowClose = true;
                    Close();
                    return;
                }
            }

            RefreshUi();
        }

        private void RefreshUi()
        {
            string display = _rawState;
            if (_stopRequested && (display == "streaming" || display == "starting")) display = "stopping";
            if (_startRequested) display = "starting";
            if (_pendingClose && display == "streaming") display = "stopping";

            string petName = ReadPetState();
            if (!string.IsNullOrEmpty(petName)) _petState.Text = "当前桌宠状态：" + petName;
            else _petState.Text = "当前桌宠状态：未获取到（状态桥尚未写入）";

            string title, sub;
            Color col;
            switch (display)
            {
                case "streaming":
                    title = "运行中 · 实时同步";
                    sub = "480×480 · 15 fps · 推流进行中";
                    col = _green;
                    break;
                case "starting":
                    title = "正在启动…";
                    sub = "正在停止 L-Connect 服务并连接水冷屏";
                    col = _amber;
                    break;
                case "stopping":
                    title = "正在停止…";
                    sub = "正在停止推流并恢复 L-Connect 服务";
                    col = _amber;
                    break;
                case "error":
                    title = "启动失败";
                    sub = string.IsNullOrEmpty(_detail) ? "请点「查看日志」排查。" : "启动失败：" + _detail;
                    col = _red;
                    break;
                case "stale":
                    title = "状态异常";
                    sub = "上次推流进程可能异常退出，可重新开启。";
                    col = _red;
                    break;
                default:
                    title = "已停止";
                    sub = "L-Connect 服务正常 · 点「开启水冷屏」开始实时同步";
                    col = _muted;
                    if (_startRequested) { title = "正在启动…"; sub = "正在启动推流助手…"; col = _amber; }
                    break;
            }
            _statusTitle.Text = title;
            _statusTitle.ForeColor = col;
            _dot.ForeColor = col;
            _statusSub.Text = sub;
            _tip.SetToolTip(_statusSub, sub);

            bool busy = _startRequested || _stopRequested || _pendingClose || display == "starting" || display == "stopping";
            bool canStart = !busy && (display == "stopped" || display == "error" || display == "stale");
            bool canStop = !busy && display == "streaming";
            _btnStart.Enabled = canStart;
            _btnStop.Enabled = canStop;
            _btnStart.BackColor = canStart ? Color.FromArgb(24, 140, 200) : Color.FromArgb(34, 65, 88);
            _btnStart.ForeColor = canStart ? Color.White : Color.FromArgb(135, 158, 174);
            _btnStop.BackColor = canStop ? Color.FromArgb(18, 48, 76) : Color.FromArgb(16, 34, 52);
            _btnStop.ForeColor = canStop ? Color.FromArgb(222, 240, 250) : Color.FromArgb(94, 118, 136);
            _btnStop.FlatAppearance.BorderColor = canStop ? Color.FromArgb(55, 110, 150) : Color.FromArgb(34, 57, 78);

            if (_notifyIcon != null)
            {
                try
                {
                    string tip = "桌宠水冷屏 · " + title;
                    if (tip.Length > 60) tip = tip.Substring(0, 60);
                    _notifyIcon.Text = tip;
                }
                catch { }
            }
            if (_trayStart != null) _trayStart.Enabled = canStart;
            if (_trayStop != null) _trayStop.Enabled = canStop;
        }

        private string ReadPetState()
        {
            try
            {
                if (!File.Exists(_stateFile)) return "";
                string j = ReadShared(_stateFile);
                string s = GetStr(j, "state");
                switch (s)
                {
                    case "idle": return "待机呼吸";
                    case "thinking": return "思考冒泡";
                    case "working": return "忙碌点按";
                    case "result": return "清点归档";
                    case "waiting": return "原地踱步张望";
                    case "success": return "雀跃庆祝";
                    case "error": return "垂头叹气";
                    default: return "";
                }
            }
            catch { return ""; }
        }

        private void OnStartClick(object sender, EventArgs e)
        {
            if (_scriptPath == null || !File.Exists(_scriptPath))
            {
                MessageBox.Show(this, "找不到启动脚本 lcd_mode.ps1。\n请确认本程序位于 dsh-pet-lcd\\tools 目录下。", "桌宠水冷屏", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return;
            }
            try
            {
                if (File.Exists(_stopFile)) { try { File.Delete(_stopFile); } catch { } }
                string ps = Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe");
                if (!File.Exists(ps)) ps = "powershell.exe";
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = ps;
                psi.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"" + _scriptPath + "\"";
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                psi.WorkingDirectory = Path.GetDirectoryName(_scriptPath);
                Process.Start(psi);
                _startRequested = true;
                _requestAt = DateTime.Now;
                _detail = "";
                RefreshUi();
            }
            catch (Exception ex)
            {
                MessageBox.Show(this, "无法启动水冷屏助手：\n" + ex.Message, "桌宠水冷屏", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        private void OnStopClick(object sender, EventArgs e)
        {
            WriteStop();
            _stopRequested = true;
            RefreshUi();
        }

        private void WriteStop()
        {
            try
            {
                Directory.CreateDirectory(_dataDir);
                File.WriteAllText(_stopFile, "stop");
            }
            catch (Exception ex)
            {
                MessageBox.Show(this, "无法请求停止推流：\n" + ex.Message, "桌宠水冷屏", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        private void OnLogClick(object sender, LinkLabelLinkClickedEventArgs e)
        {
            try
            {
                if (File.Exists(_logFile))
                    Process.Start(new ProcessStartInfo(_logFile) { UseShellExecute = true });
                else
                    MessageBox.Show(this, "还没有日志：先点一次「开启水冷屏」。", "桌宠水冷屏", MessageBoxButtons.OK, MessageBoxIcon.Information);
            }
            catch (Exception ex)
            {
                MessageBox.Show(this, ex.Message, "桌宠水冷屏", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        private void OnTrayPrefChanged(object sender, EventArgs e)
        {
            _minimizeToTray = _chkTray.Checked;
            try { File.WriteAllText(_trayPrefFile, _minimizeToTray ? "1" : "0"); } catch { }
        }

        private static string RunSchtasks(string arguments, out int exitCode)
        {
            exitCode = -1;
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = Path.Combine(Environment.SystemDirectory, "schtasks.exe");
                psi.Arguments = arguments;
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                psi.RedirectStandardOutput = true;
                psi.RedirectStandardError = true;
                using (Process p = Process.Start(psi))
                {
                    string stdout = p.StandardOutput.ReadToEnd();
                    string stderr = p.StandardError.ReadToEnd();
                    if (!p.WaitForExit(15000)) { try { p.Kill(); } catch { } return "timeout"; }
                    exitCode = p.ExitCode;
                    return (stdout + "\n" + stderr).Trim();
                }
            }
            catch (Exception ex) { return ex.Message; }
        }

        private static bool AutoStartTaskExists()
        {
            int code;
            RunSchtasks("/Query /TN \"" + AutoStartTaskName + "\"", out code);
            return code == 0;
        }

        private static string XmlEsc(string s)
        {
            return System.Security.SecurityElement.Escape(s ?? "");
        }

        private static string BuildAutoStartXml()
        {
            string exe = Application.ExecutablePath;
            string user = System.Security.Principal.WindowsIdentity.GetCurrent().Name;
            string wd = Path.GetDirectoryName(exe);
            StringBuilder sb = new StringBuilder();
            sb.AppendLine("<?xml version=\"1.0\" encoding=\"UTF-16\"?>");
            sb.AppendLine("<Task version=\"1.4\" xmlns=\"http://schemas.microsoft.com/windows/2004/02/mit/task\">");
            sb.AppendLine("  <RegistrationInfo><Description>Start dsh-pet-lcd in the system tray at logon.</Description><Author>dsh-pet-lcd</Author></RegistrationInfo>");
            sb.AppendLine("  <Triggers><LogonTrigger><Enabled>true</Enabled><UserId>" + XmlEsc(user) + "</UserId></LogonTrigger></Triggers>");
            sb.AppendLine("  <Principals><Principal id=\"Author\"><UserId>" + XmlEsc(user) + "</UserId><LogonType>InteractiveToken</LogonType><RunLevel>HighestAvailable</RunLevel></Principal></Principals>");
            sb.AppendLine("  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><AllowHardTerminate>true</AllowHardTerminate><StartWhenAvailable>true</StartWhenAvailable><RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable><IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings><AllowStartOnDemand>true</AllowStartOnDemand><Enabled>true</Enabled><Hidden>false</Hidden><RunOnlyIfIdle>false</RunOnlyIfIdle><WakeToRun>false</WakeToRun><ExecutionTimeLimit>PT0S</ExecutionTimeLimit><Priority>7</Priority></Settings>");
            sb.AppendLine("  <Actions Context=\"Author\"><Exec><Command>" + XmlEsc(exe) + "</Command><Arguments>--tray</Arguments><WorkingDirectory>" + XmlEsc(wd) + "</WorkingDirectory></Exec></Actions>");
            sb.AppendLine("</Task>");
            return sb.ToString();
        }

        private void OnAutoStartChanged(object sender, EventArgs e)
        {
            if (_autoStartBusy) return;
            bool want = _chkAutoStart.Checked;
            _autoStartBusy = true;
            this.Cursor = Cursors.WaitCursor;
            try
            {
                int code = -1;
                string output;
                if (want)
                {
                    string xmlPath = Path.Combine(_dataDir, "autostart_task.xml");
                    Directory.CreateDirectory(_dataDir);
                    File.WriteAllText(xmlPath, BuildAutoStartXml(), Encoding.Unicode);
                    output = RunSchtasks("/Create /TN \"" + AutoStartTaskName + "\" /XML \"" + xmlPath + "\" /F", out code);
                }
                else
                {
                    output = RunSchtasks("/Delete /TN \"" + AutoStartTaskName + "\" /F", out code);
                    if (code != 0 && !AutoStartTaskExists()) { code = 0; output = ""; }
                }
                if (code != 0)
                {
                    MessageBox.Show(this, "设置开机自启动失败：\n" + output, "桌宠水冷屏", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    _chkAutoStart.Checked = !want;
                    return;
                }
                bool exists = AutoStartTaskExists();
                if (exists != want)
                {
                    MessageBox.Show(this, "开机自启动设置核对失败，请检查 Windows 任务计划权限。", "桌宠水冷屏", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    _chkAutoStart.Checked = exists;
                    return;
                }
                if (want)
                {
                    MessageBox.Show(this, "开机自启动已开启。\n\n下次登录 Windows 时，控制软件会在托盘启动（不会自动开始水冷屏推流）。\n需要时请从右下角托盘图标右键选择「开启水冷屏」。", "桌宠水冷屏", MessageBoxButtons.OK, MessageBoxIcon.Information);
                }
                else
                {
                    MessageBox.Show(this, "已取消开机自启动。", "桌宠水冷屏", MessageBoxButtons.OK, MessageBoxIcon.Information);
                }
            }
            catch (Exception ex)
            {
                MessageBox.Show(this, "设置开机自启动出错：\n" + ex.Message, "桌宠水冷屏", MessageBoxButtons.OK, MessageBoxIcon.Error);
                _chkAutoStart.Checked = !want;
            }
            finally
            {
                this.Cursor = Cursors.Default;
                _autoStartBusy = false;
            }
        }

        private void HideToTray()
        {
            if (!Visible) return;
            Hide();
            if (!_trayBalloonShown && _notifyIcon != null)
            {
                _trayBalloonShown = true;
                try
                {
                    _notifyIcon.ShowBalloonTip(1500, "桌宠水冷屏在后台运行",
                        "双击托盘图标可重新打开窗口；右键可选择开启、关闭或退出。", ToolTipIcon.Info);
                }
                catch { }
            }
        }

        private void RestoreFromTray()
        {
            if (!Visible) Show();
            if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
            Activate();
            BringToFront();
        }

        private void ExitFromTray()
        {
            if (_rawState == "streaming" || _rawState == "starting" || _startRequested || _stopRequested)
                RestoreFromTray();
            Close();
        }

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            if (WindowState == FormWindowState.Minimized && _minimizeToTray && Visible)
                HideToTray();
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (_allowClose) { base.OnFormClosing(e); return; }
            bool active = _rawState == "streaming" || _rawState == "starting" || _startRequested || _stopRequested || _rawState == "stopping";
            if (!active) { base.OnFormClosing(e); return; }
            if (!_pendingClose)
            {
                DialogResult r = MessageBox.Show(this,
                    "水冷屏正在运行。\n\n关闭窗口会停止推流并恢复 L-Connect 服务。确定关闭吗？\n（想暂时隐藏窗口可点右上角最小化。）",
                    "桌宠水冷屏", MessageBoxButtons.YesNo, MessageBoxIcon.Question);
                if (r != DialogResult.Yes) { e.Cancel = true; return; }
            }
            e.Cancel = true;
            _pendingClose = true;
            if (_rawState == "streaming" && !_stopWritten) { WriteStop(); _stopWritten = true; _stopRequested = true; }
            RefreshUi();
        }

        protected override void OnFormClosed(FormClosedEventArgs e)
        {
            if (_timer != null) _timer.Stop();
            _showThreadStop = true;
            try
            {
                if (_showEvent != null) { _showEvent.Set(); _showWaiter.Join(300); _showEvent.Dispose(); }
            }
            catch { }
            if (_notifyIcon != null)
            {
                try { _notifyIcon.Visible = false; _notifyIcon.Dispose(); } catch { }
                _notifyIcon = null;
            }
            base.OnFormClosed(e);
        }
    }
}
