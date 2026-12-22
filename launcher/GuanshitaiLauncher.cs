using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace GuanshitaiLauncher
{
    internal static class Program
    {
        [STAThread]
        private static void Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            bool created;
            using (Mutex mutex = new Mutex(true, "Local\\GuanshitaiDesktopLauncher", out created))
            {
                if (!created)
                {
                    MessageBox.Show(
                        "观势台已经在运行。请切换到已打开的窗口继续操作。",
                        "观势台",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Information
                    );
                    return;
                }

                string snapshotPath = null;
                for (int i = 0; i < args.Length - 1; i++)
                {
                    if (string.Equals(args[i], "--snapshot", StringComparison.OrdinalIgnoreCase))
                    {
                        snapshotPath = args[i + 1];
                        break;
                    }
                }

                using (LauncherForm form = new LauncherForm())
                {
                    if (!string.IsNullOrEmpty(snapshotPath))
                    {
                        form.Show();
                        Application.DoEvents();
                        Thread.Sleep(180);
                        using (Bitmap bitmap = new Bitmap(form.Width, form.Height))
                        {
                            form.DrawToBitmap(bitmap, new Rectangle(0, 0, bitmap.Width, bitmap.Height));
                            bitmap.Save(snapshotPath, ImageFormat.Png);
                        }
                        form.Close();
                        return;
                    }
                    Application.Run(form);
                }
            }
        }
    }

    internal static class Palette
    {
        public static readonly Color Black = Color.FromArgb(0, 0, 0);
        public static readonly Color Surface = Color.FromArgb(8, 8, 8);
        public static readonly Color Raised = Color.FromArgb(13, 13, 13);
        public static readonly Color Hover = Color.FromArgb(23, 23, 23);
        public static readonly Color Pressed = Color.FromArgb(16, 16, 16);
        public static readonly Color Ridge = Color.FromArgb(28, 28, 28);
        public static readonly Color RidgeStrong = Color.FromArgb(43, 43, 43);
        public static readonly Color Text = Color.FromArgb(245, 245, 245);
        public static readonly Color Soft = Color.FromArgb(212, 212, 212);
        public static readonly Color Muted = Color.FromArgb(163, 163, 163);
        public static readonly Color Faint = Color.FromArgb(126, 126, 126);
        public static readonly Color Disabled = Color.FromArgb(78, 78, 78);
        public static readonly Color Lime = Color.FromArgb(204, 255, 77);
        public static readonly Color LimeHover = Color.FromArgb(220, 255, 117);
        public static readonly Color LimePressed = Color.FromArgb(183, 231, 63);
        public static readonly Color Mint = Color.FromArgb(119, 230, 212);
        public static readonly Color Coral = Color.FromArgb(255, 120, 103);
        public static readonly Color CoralHover = Color.FromArgb(255, 149, 136);
        public static readonly Color Amber = Color.FromArgb(255, 209, 102);
        public static readonly Color Ink = Color.FromArgb(5, 5, 5);
    }

    internal static class Ui
    {
        public static Font Font(float size, FontStyle style)
        {
            try
            {
                return new Font("Microsoft YaHei UI", size, style, GraphicsUnit.Point);
            }
            catch
            {
                return new Font(SystemFonts.MessageBoxFont.FontFamily, size, style, GraphicsUnit.Point);
            }
        }

        public static Font LatinFont(float size, FontStyle style)
        {
            try
            {
                return new Font("Segoe UI", size, style, GraphicsUnit.Point);
            }
            catch
            {
                return Font(size, style);
            }
        }

        public static GraphicsPath RoundedPath(Rectangle bounds, int radius)
        {
            int diameter = radius * 2;
            GraphicsPath path = new GraphicsPath();
            if (radius <= 0)
            {
                path.AddRectangle(bounds);
                return path;
            }
            path.AddArc(bounds.X, bounds.Y, diameter, diameter, 180, 90);
            path.AddArc(bounds.Right - diameter, bounds.Y, diameter, diameter, 270, 90);
            path.AddArc(bounds.Right - diameter, bounds.Bottom - diameter, diameter, diameter, 0, 90);
            path.AddArc(bounds.X, bounds.Bottom - diameter, diameter, diameter, 90, 90);
            path.CloseFigure();
            return path;
        }

        public static Color Blend(Color from, Color to, float amount)
        {
            amount = Math.Max(0f, Math.Min(1f, amount));
            return Color.FromArgb(
                (int)(from.A + (to.A - from.A) * amount),
                (int)(from.R + (to.R - from.R) * amount),
                (int)(from.G + (to.G - from.G) * amount),
                (int)(from.B + (to.B - from.B) * amount)
            );
        }
    }

    internal sealed class ActionButton : Control
    {
        private bool hovered;
        private bool pressed;
        private ButtonTone tone = ButtonTone.Primary;
        private bool danger;
        private Font labelFont;

        public enum ButtonTone
        {
            Primary,
            Secondary,
            Quiet
        }

        public ActionButton(string text, ButtonTone tone)
        {
            SetStyle(
                ControlStyles.AllPaintingInWmPaint |
                ControlStyles.UserPaint |
                ControlStyles.OptimizedDoubleBuffer |
                ControlStyles.ResizeRedraw |
                ControlStyles.Selectable,
                true
            );
            TabStop = true;
            Cursor = Cursors.Hand;
            BackColor = Palette.Black;
            ForeColor = Palette.Text;
            this.tone = tone;
            labelFont = Ui.Font(tone == ButtonTone.Primary ? 12.5f : 10.5f, FontStyle.Bold);
            Text = text;
            AccessibleName = text;
        }

        public ButtonTone Tone
        {
            get { return tone; }
            set
            {
                tone = value;
                Invalidate();
            }
        }

        public bool Danger
        {
            get { return danger; }
            set
            {
                danger = value;
                Invalidate();
            }
        }

        protected override void OnTextChanged(EventArgs e)
        {
            base.OnTextChanged(e);
            AccessibleName = Text;
            Invalidate();
        }

        protected override void OnEnabledChanged(EventArgs e)
        {
            base.OnEnabledChanged(e);
            Cursor = Enabled ? Cursors.Hand : Cursors.Default;
            Invalidate();
        }

        protected override void OnMouseEnter(EventArgs e)
        {
            hovered = true;
            Invalidate();
            base.OnMouseEnter(e);
        }

        protected override void OnMouseLeave(EventArgs e)
        {
            hovered = false;
            pressed = false;
            Invalidate();
            base.OnMouseLeave(e);
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            if (e.Button == MouseButtons.Left && Enabled)
            {
                pressed = true;
                Focus();
                Invalidate();
            }
            base.OnMouseDown(e);
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            pressed = false;
            Invalidate();
            base.OnMouseUp(e);
        }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            if (e.KeyCode == Keys.Enter || e.KeyCode == Keys.Space)
            {
                e.Handled = true;
                if (Enabled)
                {
                    OnClick(EventArgs.Empty);
                }
            }
            base.OnKeyDown(e);
        }

        protected override void OnGotFocus(EventArgs e)
        {
            Invalidate();
            base.OnGotFocus(e);
        }

        protected override void OnLostFocus(EventArgs e)
        {
            Invalidate();
            base.OnLostFocus(e);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics graphics = e.Graphics;
            graphics.SmoothingMode = SmoothingMode.AntiAlias;
            Rectangle bounds = new Rectangle(0, 0, Width - 1, Height - 1);

            Color background;
            Color border;
            Color foreground;
            if (!Enabled)
            {
                background = tone == ButtonTone.Primary ? Color.FromArgb(42, 50, 25) : Palette.Black;
                border = tone == ButtonTone.Primary ? Color.FromArgb(42, 50, 25) : Palette.Ridge;
                foreground = tone == ButtonTone.Primary ? Color.FromArgb(112, 124, 86) : Palette.Disabled;
            }
            else if (tone == ButtonTone.Primary)
            {
                Color baseColor = danger ? Palette.Coral : Palette.Lime;
                background = pressed
                    ? (danger ? Color.FromArgb(232, 98, 82) : Palette.LimePressed)
                    : (hovered ? (danger ? Palette.CoralHover : Palette.LimeHover) : baseColor);
                border = background;
                foreground = Palette.Ink;
            }
            else if (tone == ButtonTone.Secondary)
            {
                background = pressed ? Palette.Pressed : (hovered ? Palette.Hover : Palette.Raised);
                border = hovered ? Color.FromArgb(70, 70, 70) : Palette.RidgeStrong;
                foreground = Palette.Text;
            }
            else
            {
                background = pressed ? Palette.Pressed : (hovered ? Palette.Hover : Palette.Black);
                border = background;
                foreground = hovered ? Palette.Text : Palette.Muted;
            }

            using (GraphicsPath path = Ui.RoundedPath(bounds, tone == ButtonTone.Quiet ? 8 : 11))
            {
                using (SolidBrush fill = new SolidBrush(background))
                {
                    graphics.FillPath(fill, path);
                }
                if (tone != ButtonTone.Primary || !Enabled)
                {
                    using (Pen pen = new Pen(border, 1f))
                    {
                        graphics.DrawPath(pen, path);
                    }
                }
            }

            if (Focused)
            {
                Rectangle focusBounds = new Rectangle(3, 3, Width - 7, Height - 7);
                using (GraphicsPath focusPath = Ui.RoundedPath(focusBounds, tone == ButtonTone.Quiet ? 6 : 9))
                using (Pen focusPen = new Pen(tone == ButtonTone.Primary ? Palette.Mint : Palette.Lime, 2f))
                {
                    graphics.DrawPath(focusPen, focusPath);
                }
            }

            TextRenderer.DrawText(
                graphics,
                Text,
                labelFont,
                ClientRectangle,
                foreground,
                TextFormatFlags.HorizontalCenter |
                TextFormatFlags.VerticalCenter |
                TextFormatFlags.SingleLine |
                TextFormatFlags.NoPadding |
                TextFormatFlags.EndEllipsis
            );
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing && labelFont != null)
            {
                labelFont.Dispose();
                labelFont = null;
            }
            base.Dispose(disposing);
        }
    }

    internal sealed class ChromeButton : Control
    {
        private bool hovered;
        private bool pressed;
        private readonly bool closeButton;

        public ChromeButton(bool closeButton)
        {
            SetStyle(
                ControlStyles.AllPaintingInWmPaint |
                ControlStyles.UserPaint |
                ControlStyles.OptimizedDoubleBuffer |
                ControlStyles.ResizeRedraw |
                ControlStyles.Selectable,
                true
            );
            this.closeButton = closeButton;
            TabStop = true;
            Cursor = Cursors.Hand;
            AccessibleName = closeButton ? "关闭" : "最小化";
        }

        protected override void OnMouseEnter(EventArgs e)
        {
            hovered = true;
            Invalidate();
            base.OnMouseEnter(e);
        }

        protected override void OnMouseLeave(EventArgs e)
        {
            hovered = false;
            pressed = false;
            Invalidate();
            base.OnMouseLeave(e);
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            if (e.Button == MouseButtons.Left)
            {
                pressed = true;
                Focus();
                Invalidate();
            }
            base.OnMouseDown(e);
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            pressed = false;
            Invalidate();
            base.OnMouseUp(e);
        }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            if (e.KeyCode == Keys.Enter || e.KeyCode == Keys.Space)
            {
                e.Handled = true;
                OnClick(EventArgs.Empty);
            }
            base.OnKeyDown(e);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics graphics = e.Graphics;
            graphics.SmoothingMode = SmoothingMode.AntiAlias;
            Color background = pressed
                ? (closeButton ? Color.FromArgb(128, 43, 43) : Palette.Pressed)
                : (hovered ? (closeButton ? Color.FromArgb(100, 34, 34) : Palette.Hover) : Palette.Black);
            using (SolidBrush fill = new SolidBrush(background))
            {
                graphics.FillRectangle(fill, ClientRectangle);
            }
            if (Focused)
            {
                using (Pen focus = new Pen(Palette.Mint, 2f))
                {
                    graphics.DrawRectangle(focus, 2, 2, Width - 5, Height - 5);
                }
            }
            Color ink = hovered ? Palette.Text : Palette.Muted;
            using (Pen pen = new Pen(ink, 1.4f))
            {
                float cx = Width / 2f;
                float cy = Height / 2f;
                if (closeButton)
                {
                    graphics.DrawLine(pen, cx - 4.5f, cy - 4.5f, cx + 4.5f, cy + 4.5f);
                    graphics.DrawLine(pen, cx + 4.5f, cy - 4.5f, cx - 4.5f, cy + 4.5f);
                }
                else
                {
                    graphics.DrawLine(pen, cx - 5f, cy + 1f, cx + 5f, cy + 1f);
                }
            }
        }
    }

    internal sealed class StageRail : Control
    {
        private readonly string[] labels = new string[]
        {
            "配置 DeepSeek",
            "扫码登录",
            "采集与诊断",
            "打开报告"
        };
        private readonly Font labelFont;
        private int currentStage = -1;
        private bool completed;

        public StageRail()
        {
            SetStyle(
                ControlStyles.AllPaintingInWmPaint |
                ControlStyles.UserPaint |
                ControlStyles.OptimizedDoubleBuffer |
                ControlStyles.ResizeRedraw,
                true
            );
            BackColor = Palette.Surface;
            labelFont = Ui.Font(10f, FontStyle.Bold);
        }

        public int CurrentStage
        {
            get { return currentStage; }
            set
            {
                currentStage = Math.Max(-1, Math.Min(3, value));
                Invalidate();
            }
        }

        public bool Completed
        {
            get { return completed; }
            set
            {
                completed = value;
                Invalidate();
            }
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics graphics = e.Graphics;
            graphics.SmoothingMode = SmoothingMode.AntiAlias;
            Rectangle panel = new Rectangle(0, 0, Width - 1, Height - 1);
            using (GraphicsPath panelPath = Ui.RoundedPath(panel, 14))
            {
                using (SolidBrush fill = new SolidBrush(Palette.Surface))
                {
                    graphics.FillPath(fill, panelPath);
                }
                using (Pen border = new Pen(Palette.Ridge, 1f))
                {
                    graphics.DrawPath(border, panelPath);
                }
            }

            float left = 58f;
            float right = Width - 58f;
            float gap = (right - left) / 3f;
            float nodeY = 30f;
            for (int i = 0; i < 3; i++)
            {
                float x1 = left + gap * i + 8f;
                float x2 = left + gap * (i + 1) - 8f;
                Color connector = completed
                    ? Palette.Mint
                    : (i < currentStage ? Ui.Blend(Palette.RidgeStrong, Palette.Mint, 0.7f) : Palette.RidgeStrong);
                using (Pen line = new Pen(connector, 1.5f))
                {
                    graphics.DrawLine(line, x1, nodeY, x2, nodeY);
                }
            }

            for (int i = 0; i < labels.Length; i++)
            {
                float x = left + gap * i;
                bool done = completed || i < currentStage;
                bool active = !completed && i == currentStage;
                Color nodeFill = done ? Palette.Mint : (active ? Palette.Lime : Color.FromArgb(18, 18, 18));
                Color nodeBorder = done ? Palette.Mint : (active ? Palette.Lime : Color.FromArgb(72, 72, 72));
                if (active)
                {
                    using (Pen halo = new Pen(Color.FromArgb(70, 204, 255, 77), 2f))
                    {
                        graphics.DrawEllipse(halo, x - 9f, nodeY - 9f, 18f, 18f);
                    }
                }
                using (SolidBrush fill = new SolidBrush(nodeFill))
                using (Pen border = new Pen(nodeBorder, 1f))
                {
                    graphics.FillEllipse(fill, x - 5f, nodeY - 5f, 10f, 10f);
                    graphics.DrawEllipse(border, x - 5f, nodeY - 5f, 10f, 10f);
                }

                Rectangle textBounds = new Rectangle((int)(x - gap / 2f), 48, (int)gap, 24);
                Color textColor = active ? Palette.Text : (done ? Palette.Soft : Palette.Faint);
                TextRenderer.DrawText(
                    graphics,
                    labels[i],
                    labelFont,
                    textBounds,
                    textColor,
                    TextFormatFlags.HorizontalCenter |
                    TextFormatFlags.VerticalCenter |
                    TextFormatFlags.SingleLine |
                    TextFormatFlags.NoPadding
                );
            }
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing && labelFont != null)
            {
                labelFont.Dispose();
            }
            base.Dispose(disposing);
        }
    }

    internal sealed class StatusPanel : Control
    {
        private readonly Font statusFont;
        private readonly Font percentFont;
        private readonly Font phaseFont;
        private readonly Font detailFont;
        private string statusText = "准备就绪";
        private string phaseText = "等待开始";
        private string detailText = "点击下方按钮，开始一次号主授权的单账号诊断。";
        private int progressValue;
        private Color accentColor = Palette.Lime;

        public StatusPanel()
        {
            SetStyle(
                ControlStyles.AllPaintingInWmPaint |
                ControlStyles.UserPaint |
                ControlStyles.OptimizedDoubleBuffer |
                ControlStyles.ResizeRedraw,
                true
            );
            BackColor = Palette.Surface;
            statusFont = Ui.Font(10f, FontStyle.Bold);
            percentFont = Ui.LatinFont(12.5f, FontStyle.Bold);
            phaseFont = Ui.Font(18f, FontStyle.Bold);
            detailFont = Ui.Font(10.5f, FontStyle.Regular);
        }

        public string StatusText
        {
            get { return statusText; }
            set { statusText = value ?? ""; Invalidate(); }
        }

        public string PhaseText
        {
            get { return phaseText; }
            set { phaseText = value ?? ""; Invalidate(); }
        }

        public string DetailText
        {
            get { return detailText; }
            set { detailText = value ?? ""; Invalidate(); }
        }

        public int ProgressValue
        {
            get { return progressValue; }
            set
            {
                progressValue = Math.Max(0, Math.Min(100, value));
                Invalidate();
            }
        }

        public Color AccentColor
        {
            get { return accentColor; }
            set { accentColor = value; Invalidate(); }
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics graphics = e.Graphics;
            graphics.SmoothingMode = SmoothingMode.AntiAlias;
            Rectangle panel = new Rectangle(0, 0, Width - 1, Height - 1);
            using (GraphicsPath path = Ui.RoundedPath(panel, 14))
            {
                using (SolidBrush fill = new SolidBrush(Palette.Surface))
                {
                    graphics.FillPath(fill, path);
                }
                using (Pen border = new Pen(Palette.Ridge, 1f))
                {
                    graphics.DrawPath(border, path);
                }
            }

            using (SolidBrush dot = new SolidBrush(accentColor))
            {
                graphics.FillEllipse(dot, 20f, 20f, 7f, 7f);
            }
            Rectangle statusBounds = new Rectangle(34, 13, 460, 22);
            TextRenderer.DrawText(
                graphics,
                statusText,
                statusFont,
                statusBounds,
                accentColor,
                TextFormatFlags.Left |
                TextFormatFlags.VerticalCenter |
                TextFormatFlags.SingleLine |
                TextFormatFlags.NoPadding
            );
            Rectangle percentBounds = new Rectangle(Width - 92, 10, 72, 26);
            TextRenderer.DrawText(
                graphics,
                progressValue.ToString() + "%",
                percentFont,
                percentBounds,
                accentColor,
                TextFormatFlags.Right |
                TextFormatFlags.VerticalCenter |
                TextFormatFlags.SingleLine |
                TextFormatFlags.NoPadding
            );

            Rectangle phaseBounds = new Rectangle(20, 42, Width - 40, 32);
            TextRenderer.DrawText(
                graphics,
                phaseText,
                phaseFont,
                phaseBounds,
                Palette.Text,
                TextFormatFlags.Left |
                TextFormatFlags.VerticalCenter |
                TextFormatFlags.SingleLine |
                TextFormatFlags.EndEllipsis |
                TextFormatFlags.NoPadding
            );

            Rectangle detailBounds = new Rectangle(20, 77, Width - 40, 37);
            TextRenderer.DrawText(
                graphics,
                detailText,
                detailFont,
                detailBounds,
                Palette.Muted,
                TextFormatFlags.Left |
                TextFormatFlags.Top |
                TextFormatFlags.WordBreak |
                TextFormatFlags.EndEllipsis |
                TextFormatFlags.NoPadding
            );

            Rectangle track = new Rectangle(20, 126, Width - 40, 6);
            using (GraphicsPath trackPath = Ui.RoundedPath(track, 3))
            using (SolidBrush trackFill = new SolidBrush(Color.FromArgb(30, 30, 30)))
            {
                graphics.FillPath(trackFill, trackPath);
            }
            if (progressValue > 0)
            {
                int fillWidth = Math.Max(4, (int)Math.Round(track.Width * (progressValue / 100f)));
                Rectangle fillRect = new Rectangle(track.X, track.Y, Math.Min(track.Width, fillWidth), track.Height);
                using (GraphicsPath fillPath = Ui.RoundedPath(fillRect, 3))
                using (SolidBrush fill = new SolidBrush(accentColor))
                {
                    graphics.FillPath(fill, fillPath);
                }
            }
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                statusFont.Dispose();
                percentFont.Dispose();
                phaseFont.Dispose();
                detailFont.Dispose();
            }
            base.Dispose(disposing);
        }
    }

    internal sealed class LauncherForm : Form
    {
        private const int WmNcLButtonDown = 0xA1;
        private const int HtCaption = 0x2;
        private const uint JobObjectLimitKillOnJobClose = 0x2000;
        private const int JobObjectExtendedLimitInformationClass = 9;

        [StructLayout(LayoutKind.Sequential)]
        private struct JobObjectBasicLimitInformation
        {
            public long PerProcessUserTimeLimit;
            public long PerJobUserTimeLimit;
            public uint LimitFlags;
            public UIntPtr MinimumWorkingSetSize;
            public UIntPtr MaximumWorkingSetSize;
            public uint ActiveProcessLimit;
            public UIntPtr Affinity;
            public uint PriorityClass;
            public uint SchedulingClass;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct IoCounters
        {
            public ulong ReadOperationCount;
            public ulong WriteOperationCount;
            public ulong OtherOperationCount;
            public ulong ReadTransferCount;
            public ulong WriteTransferCount;
            public ulong OtherTransferCount;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct JobObjectExtendedLimitInformation
        {
            public JobObjectBasicLimitInformation BasicLimitInformation;
            public IoCounters IoInfo;
            public UIntPtr ProcessMemoryLimit;
            public UIntPtr JobMemoryLimit;
            public UIntPtr PeakProcessMemoryUsed;
            public UIntPtr PeakJobMemoryUsed;
        }

        [DllImport("user32.dll")]
        private static extern bool ReleaseCapture();

        [DllImport("user32.dll")]
        private static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr CreateJobObject(IntPtr attributes, string name);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool SetInformationJobObject(
            IntPtr job,
            int informationClass,
            ref JobObjectExtendedLimitInformation information,
            uint length
        );

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool TerminateJobObject(IntPtr job, uint exitCode);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool CloseHandle(IntPtr handle);

        private readonly string baseDir;
        private readonly string appDir;
        private readonly string runtimeDir;
        private readonly string pythonPath;
        private readonly string scriptPath;
        private readonly string documentsRoot;
        private readonly string logsDir;
        private readonly string profilesRoot;
        private string profileDir;
        private readonly object logLock = new object();
        private readonly object processLock = new object();
        private readonly System.Windows.Forms.Timer statusTimer;

        private PictureBox badgeBox;
        private StageRail stageRail;
        private StatusPanel statusPanel;
        private ActionButton primaryButton;
        private ActionButton reportButton;
        private ActionButton recordsButton;
        private ActionButton logButton;
        private ChromeButton minimizeButton;
        private ChromeButton closeButton;
        private Image badgeImage;
        private Font brandFont;
        private Font brandSubFont;
        private Font headlineFont;
        private Font subheadFont;
        private Font badgeFont;
        private Font footerFont;

        private Process flowProcess;
        private Process preflightProcess;
        private IntPtr jobHandle = IntPtr.Zero;
        private bool isRunning;
        private bool stopRequested;
        private bool setupOpened;
        private string currentRunDir;
        private string currentLogPath;
        private string stageUrl;
        private string reportUrl;
        private string recoveryDir;
        private bool reuseRawRun;
        private int lastProgress;
        private string lastState;
        private string lastPhase;
        private string lastDetail;

        public LauncherForm()
        {
            baseDir = AppDomain.CurrentDomain.BaseDirectory;
            appDir = Path.Combine(baseDir, "app");
            runtimeDir = Path.Combine(baseDir, "runtime");
            pythonPath = Path.Combine(runtimeDir, "python.exe");
            scriptPath = Path.Combine(appDir, "scripts", "run_douyin_flow.py");
            string dataOverride = Environment.GetEnvironmentVariable("GUANSHITAI_DATA_DIR");
            string userProfile = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            if (string.IsNullOrWhiteSpace(userProfile))
            {
                userProfile = Environment.GetEnvironmentVariable("USERPROFILE");
            }
            string documentsDir = Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
            if (string.IsNullOrWhiteSpace(documentsDir))
            {
                documentsDir = Path.Combine(userProfile ?? "", "Documents");
            }
            string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            if (string.IsNullOrWhiteSpace(localAppData))
            {
                localAppData = Environment.GetEnvironmentVariable("LOCALAPPDATA");
            }
            if (string.IsNullOrWhiteSpace(localAppData))
            {
                localAppData = Path.Combine(userProfile ?? "", "AppData", "Local");
            }
            documentsRoot = string.IsNullOrWhiteSpace(dataOverride)
                ? Path.Combine(documentsDir, "Guanshitai")
                : Path.GetFullPath(dataOverride);
            logsDir = Path.Combine(localAppData, "Guanshitai", "logs");
            profilesRoot = Path.Combine(localAppData, "Guanshitai", "browser-profiles");

            Text = "观势台";
            ClientSize = new Size(840, 610);
            MinimumSize = new Size(840, 610);
            MaximumSize = new Size(840, 610);
            StartPosition = FormStartPosition.CenterScreen;
            FormBorderStyle = FormBorderStyle.None;
            BackColor = Palette.Black;
            DoubleBuffered = true;
            AutoScaleMode = AutoScaleMode.Dpi;
            KeyPreview = true;
            try
            {
                Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            }
            catch
            {
            }

            BuildUi();
            LoadBadge();
            UpdateWindowRegion();
            WireEvents();

            statusTimer = new System.Windows.Forms.Timer();
            statusTimer.Interval = 450;
            statusTimer.Tick += StatusTimerTick;

            ResetToReady();
            bool needsRecovery;
            string latestRun = FindLatestActionableRun(out needsRecovery);
            if (!string.IsNullOrEmpty(latestRun))
            {
                reportButton.Enabled = true;
                if (needsRecovery)
                {
                    currentRunDir = latestRun;
                    recoveryDir = latestRun;
                    lastProgress = 71;
                    reportButton.Text = "复用原始数据";
                    UpdateVisual(
                        "发现已采集数据",
                        "可复用原始数据",
                        "上次采集的快照仍保存在本机，无需重新扫码；点击“复用原始数据”直接生成诊断报告。",
                        71,
                        2,
                        Palette.Lime
                    );
                }
            }
        }

        private void BuildUi()
        {
            brandFont = Ui.Font(16.5f, FontStyle.Bold);
            brandSubFont = Ui.LatinFont(8.3f, FontStyle.Bold);
            headlineFont = Ui.Font(29f, FontStyle.Bold);
            subheadFont = Ui.Font(11.2f, FontStyle.Regular);
            badgeFont = Ui.Font(9.5f, FontStyle.Bold);
            footerFont = Ui.Font(9.3f, FontStyle.Regular);

            badgeBox = new PictureBox();
            badgeBox.Location = new Point(28, 13);
            badgeBox.Size = new Size(48, 48);
            badgeBox.SizeMode = PictureBoxSizeMode.Zoom;
            badgeBox.BackColor = Palette.Black;
            badgeBox.TabStop = false;
            Controls.Add(badgeBox);

            Label brandLabel = new Label();
            brandLabel.Text = "观势台";
            brandLabel.Font = brandFont;
            brandLabel.ForeColor = Palette.Text;
            brandLabel.AutoSize = true;
            brandLabel.Location = new Point(88, 16);
            brandLabel.BackColor = Palette.Black;
            Controls.Add(brandLabel);

            Label brandSubLabel = new Label();
            brandSubLabel.Text = "ACCOUNT SIGNAL DESK";
            brandSubLabel.Font = brandSubFont;
            brandSubLabel.ForeColor = Palette.Faint;
            brandSubLabel.AutoSize = true;
            brandSubLabel.Location = new Point(89, 43);
            brandSubLabel.BackColor = Palette.Black;
            Controls.Add(brandSubLabel);

            minimizeButton = new ChromeButton(false);
            minimizeButton.Location = new Point(760, 12);
            minimizeButton.Size = new Size(34, 36);
            Controls.Add(minimizeButton);

            closeButton = new ChromeButton(true);
            closeButton.Location = new Point(794, 12);
            closeButton.Size = new Size(34, 36);
            Controls.Add(closeButton);

            Label headline = new Label();
            headline.Text = "一键开始账号诊断";
            headline.Font = headlineFont;
            headline.ForeColor = Palette.Text;
            headline.AutoSize = true;
            headline.Location = new Point(30, 88);
            headline.BackColor = Palette.Black;
            Controls.Add(headline);

            Label subhead = new Label();
            subhead.Text = "连接 DeepSeek、扫码登录、采集数据并生成报告，都在这个窗口里启动。";
            subhead.Font = subheadFont;
            subhead.ForeColor = Palette.Muted;
            subhead.AutoSize = true;
            subhead.Location = new Point(32, 144);
            subhead.BackColor = Palette.Black;
            Controls.Add(subhead);

            Label privacy = new Label();
            privacy.Text = "本机运行 · Key 加密保存";
            privacy.Font = badgeFont;
            privacy.ForeColor = Palette.Mint;
            privacy.AutoSize = true;
            privacy.Location = new Point(666, 98);
            privacy.BackColor = Palette.Black;
            Controls.Add(privacy);

            stageRail = new StageRail();
            stageRail.Location = new Point(32, 188);
            stageRail.Size = new Size(776, 88);
            Controls.Add(stageRail);

            statusPanel = new StatusPanel();
            statusPanel.Location = new Point(32, 290);
            statusPanel.Size = new Size(776, 156);
            Controls.Add(statusPanel);

            primaryButton = new ActionButton("开始诊断", ActionButton.ButtonTone.Primary);
            primaryButton.Location = new Point(32, 472);
            primaryButton.Size = new Size(220, 52);
            Controls.Add(primaryButton);

            reportButton = new ActionButton("打开最近报告", ActionButton.ButtonTone.Secondary);
            reportButton.Location = new Point(268, 472);
            reportButton.Size = new Size(160, 52);
            Controls.Add(reportButton);

            recordsButton = new ActionButton("打开诊断记录", ActionButton.ButtonTone.Secondary);
            recordsButton.Location = new Point(440, 472);
            recordsButton.Size = new Size(160, 52);
            Controls.Add(recordsButton);

            logButton = new ActionButton("查看运行日志", ActionButton.ButtonTone.Quiet);
            logButton.Location = new Point(612, 472);
            logButton.Size = new Size(196, 52);
            Controls.Add(logButton);

            Label footer = new Label();
            footer.Text = "首次运行先填写 DeepSeek Key；每轮诊断使用全新浏览器会话，切换账号会重新扫码。";
            footer.Font = footerFont;
            footer.ForeColor = Palette.Faint;
            footer.AutoSize = true;
            footer.Location = new Point(32, 557);
            footer.BackColor = Palette.Black;
            Controls.Add(footer);
        }

        private void LoadBadge()
        {
            try
            {
                using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("fox-badge.png"))
                {
                    if (stream != null)
                    {
                        using (Image loaded = Image.FromStream(stream))
                        {
                            badgeImage = new Bitmap(loaded);
                            badgeBox.Image = badgeImage;
                        }
                    }
                }
            }
            catch
            {
                badgeBox.BackColor = Palette.Lime;
            }
        }

        private void WireEvents()
        {
            primaryButton.Click += PrimaryButtonClick;
            reportButton.Click += ReportButtonClick;
            recordsButton.Click += delegate { OpenRecords(); };
            logButton.Click += delegate { OpenLog(); };
            minimizeButton.Click += delegate { WindowState = FormWindowState.Minimized; };
            closeButton.Click += delegate { Close(); };

            MouseDown += DragWindow;
            badgeBox.MouseDown += DragWindow;
            foreach (Control control in Controls)
            {
                if (control is Label)
                {
                    control.MouseDown += DragWindow;
                }
            }
            FormClosing += HandleFormClosing;
            FormClosed += HandleFormClosed;
            Resize += delegate { UpdateWindowRegion(); };
        }

        private void DragWindow(object sender, MouseEventArgs e)
        {
            if (e.Button == MouseButtons.Left)
            {
                ReleaseCapture();
                SendMessage(Handle, WmNcLButtonDown, (IntPtr)HtCaption, IntPtr.Zero);
            }
        }

        private void UpdateWindowRegion()
        {
            if (ClientSize.Width <= 0 || ClientSize.Height <= 0)
            {
                return;
            }
            using (GraphicsPath path = Ui.RoundedPath(new Rectangle(0, 0, Width, Height), 20))
            {
                Region previous = Region;
                Region = new Region(path);
                if (previous != null)
                {
                    previous.Dispose();
                }
            }
        }

        protected override void OnPaintBackground(PaintEventArgs e)
        {
            e.Graphics.Clear(Palette.Black);
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            if (primaryButton != null && primaryButton.Enabled)
            {
                primaryButton.Focus();
            }
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Graphics graphics = e.Graphics;
            graphics.SmoothingMode = SmoothingMode.AntiAlias;
            using (Pen divider = new Pen(Palette.Ridge, 1f))
            {
                graphics.DrawLine(divider, 0, 68, Width, 68);
            }
            using (GraphicsPath border = Ui.RoundedPath(new Rectangle(0, 0, Width - 1, Height - 1), 20))
            using (Pen outline = new Pen(Color.FromArgb(38, 38, 38), 1f))
            {
                graphics.DrawPath(outline, border);
            }
        }

        private bool LayoutReady(out string problem)
        {
            if (!File.Exists(pythonPath))
            {
                problem = "缺少 runtime\\python.exe。请重新解压完整的观势台 Windows 压缩包。";
                return false;
            }
            if (!File.Exists(scriptPath))
            {
                problem = "缺少 app\\scripts\\run_douyin_flow.py。请不要单独移动 exe。";
                return false;
            }
            problem = "";
            return true;
        }

        private void PrimaryButtonClick(object sender, EventArgs e)
        {
            if (isRunning)
            {
                StopFlow();
                return;
            }
            string problem;
            if (!LayoutReady(out problem))
            {
                SetError("安装包不完整", problem);
                return;
            }
            StartFlow();
        }

        private ProcessStartInfo PythonStartInfo(string arguments)
        {
            ProcessStartInfo info = new ProcessStartInfo();
            info.FileName = pythonPath;
            info.Arguments = arguments;
            info.WorkingDirectory = appDir;
            info.UseShellExecute = false;
            info.CreateNoWindow = true;
            info.RedirectStandardOutput = true;
            info.RedirectStandardError = true;
            info.StandardOutputEncoding = Encoding.UTF8;
            info.StandardErrorEncoding = Encoding.UTF8;
            info.EnvironmentVariables["PYTHONUTF8"] = "1";
            info.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            info.EnvironmentVariables["PYTHONUNBUFFERED"] = "1";
            info.EnvironmentVariables.Remove("PYTHONHOME");
            info.EnvironmentVariables["PYTHONPATH"] = Path.Combine(runtimeDir, "Lib", "site-packages");
            return info;
        }

        private bool RunPreflight(out string error)
        {
            error = "";
            try
            {
                ProcessStartInfo info = PythonStartInfo("-c \"import DrissionPage, openpyxl\"");
                using (Process process = new Process())
                {
                    process.StartInfo = info;
                    process.Start();
                    lock (processLock)
                    {
                        preflightProcess = process;
                    }
                    bool exited = process.WaitForExit(30000);
                    lock (processLock)
                    {
                        if (object.ReferenceEquals(preflightProcess, process))
                        {
                            preflightProcess = null;
                        }
                    }
                    if (!exited)
                    {
                        try
                        {
                            KillProcessTree(process.Id);
                        }
                        catch
                        {
                        }
                        error = "本地运行环境检查超时，请重试或查看日志。";
                        return false;
                    }
                    if (process.ExitCode != 0)
                    {
                        string detail = process.StandardError.ReadToEnd();
                        error = "本地运行组件无法启动。请重新解压完整安装包。" +
                            (string.IsNullOrEmpty(detail) ? "" : " " + FirstLine(detail));
                        return false;
                    }
                }
                return true;
            }
            catch (Exception ex)
            {
                error = "本地运行环境检查失败：" + ex.Message;
                return false;
            }
        }

        private void StartFlow()
        {
            Directory.CreateDirectory(documentsRoot);
            Directory.CreateDirectory(logsDir);
            string stamp = DateTime.Now.ToString("yyyyMMdd-HHmmss");
            StopCompletedFlowProcess();
            recoveryDir = null;
            reuseRawRun = false;
            reportButton.Text = "打开最近报告";
            profileDir = Path.Combine(
                profilesRoot,
                "run-" + stamp + "-" + Guid.NewGuid().ToString("N").Substring(0, 8)
            );
            Directory.CreateDirectory(profileDir);
            CleanupOtherProfiles();
            currentRunDir = Path.Combine(documentsRoot, stamp);
            currentLogPath = Path.Combine(logsDir, "launcher-" + stamp + ".log");
            Directory.CreateDirectory(currentRunDir);
            lastProgress = 0;
            lastState = "";
            lastPhase = "";
            lastDetail = "";
            setupOpened = false;
            stopRequested = false;
            stageUrl = null;
            reportUrl = null;
            isRunning = true;

            AppendLog("================================================================");
            AppendLog("观势台桌面启动器 " + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss"));
            AppendLog("诊断输出：" + currentRunDir);

            UpdateVisual(
                "正在检查环境",
                "核对本地运行组件",
                "确认桌面版内置的浏览器采集、表格解析和报告组件均可启动。",
                3,
                0,
                Palette.Lime
            );
            primaryButton.Enabled = false;
            reportButton.Enabled = false;
            Refresh();

            ThreadPool.QueueUserWorkItem(delegate
            {
                string preflightError;
                bool ready = RunPreflight(out preflightError);
                if (IsDisposed)
                {
                    return;
                }
                try
                {
                    BeginInvoke(
                        new Action<bool, string>(delegate(bool success, string message)
                        {
                            if (!isRunning || stopRequested)
                            {
                                return;
                            }
                            if (!success)
                            {
                                AppendLog(message);
                                SetError("运行环境检查失败", message);
                                return;
                            }
                            AppendLog("本地运行环境检查通过。");
                            LaunchFlowProcess();
                        }),
                        ready,
                        preflightError
                    );
                }
                catch
                {
                }
            });
        }

        private void LaunchFlowProcess(bool reuseRaw = false)
        {
            reuseRawRun = reuseRaw;
            string arguments =
                Quote(scriptPath) +
                " --profile " + Quote(profileDir) +
                " --output-dir " + Quote(currentRunDir) +
                " --serve-after-complete 0";
            if (reuseRaw)
            {
                arguments += " --reuse-raw --no-setup-page --no-wait-export";
            }
            ProcessStartInfo info = PythonStartInfo(arguments);
            AppendLog("启动命令：" + info.FileName + " " + info.Arguments);

            flowProcess = new Process();
            flowProcess.StartInfo = info;
            flowProcess.OutputDataReceived += delegate(object sender, DataReceivedEventArgs args)
            {
                if (args.Data != null)
                {
                    HandleProcessLine(args.Data, false);
                }
            };
            flowProcess.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs args)
            {
                if (args.Data != null)
                {
                    HandleProcessLine(args.Data, true);
                }
            };
            flowProcess.Exited += FlowProcessExited;

            try
            {
                CreateJobForRun();
                flowProcess.Start();
                if (jobHandle != IntPtr.Zero && !AssignProcessToJobObject(jobHandle, flowProcess.Handle))
                {
                    AppendLog("无法把诊断进程加入桌面任务组，将使用备用停止方式。");
                }
                flowProcess.BeginOutputReadLine();
                flowProcess.BeginErrorReadLine();
                primaryButton.Text = "停止诊断";
                primaryButton.Danger = true;
                primaryButton.Enabled = true;
                primaryButton.Focus();
                reportButton.Enabled = false;
                stageRail.Completed = false;
                statusTimer.Start();
                if (reuseRawRun)
                {
                    stageRail.CurrentStage = 1;
                    UpdateVisual(
                        "正在复用原始数据",
                        "正在建立统一数据口径",
                        "已跳过扫码和浏览器采集，直接使用本机原始快照重新计算诊断。",
                        71,
                        1,
                        Palette.Lime
                    );
                }
                else
                {
                    stageRail.CurrentStage = 0;
                    UpdateVisual(
                        "正在启动",
                        "连接 DeepSeek 与浏览器",
                        "首次运行会先打开本机配置页；填写自己的 Key 后会自动进入扫码扫描。",
                        5,
                        0,
                        Palette.Lime
                    );
                }
            }
            catch (Exception ex)
            {
                AppendLog("启动失败：" + ex);
                isRunning = false;
                SetError("无法启动诊断", ex.Message + " 请查看运行日志。");
            }
        }

        private void StopCompletedFlowProcess()
        {
            if (!isRunning && flowProcess != null)
            {
                try
                {
                    flowProcess.Exited -= FlowProcessExited;
                }
                catch
                {
                }
                try
                {
                    if (jobHandle != IntPtr.Zero)
                    {
                        TerminateJobObject(jobHandle, 1);
                    }
                    else if (!flowProcess.HasExited)
                    {
                        KillProcessTree(flowProcess.Id);
                    }
                }
                catch
                {
                }
                try
                {
                    flowProcess.WaitForExit(1500);
                }
                catch
                {
                }
                try
                {
                    flowProcess.Dispose();
                }
                catch
                {
                }
                flowProcess = null;
                if (jobHandle != IntPtr.Zero)
                {
                    CloseHandle(jobHandle);
                    jobHandle = IntPtr.Zero;
                }
            }
        }

        private void CleanupOtherProfiles()
        {
            if (string.IsNullOrEmpty(profilesRoot) || !Directory.Exists(profilesRoot))
            {
                return;
            }
            try
            {
                string root = Path.GetFullPath(profilesRoot).TrimEnd('\\');
                foreach (string directory in Directory.GetDirectories(profilesRoot, "run-*"))
                {
                    string target = Path.GetFullPath(directory).TrimEnd('\\');
                    if (string.Equals(target, Path.GetFullPath(profileDir).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase))
                    {
                        continue;
                    }
                    if (!target.StartsWith(root + "\\", StringComparison.OrdinalIgnoreCase))
                    {
                        continue;
                    }
                    try
                    {
                        Directory.Delete(target, true);
                    }
                    catch
                    {
                    }
                }
            }
            catch (Exception ex)
            {
                AppendLog("旧扫码会话清理失败：" + ex.Message);
            }
        }

        private void ReportButtonClick(object sender, EventArgs e)
        {
            if (!string.IsNullOrEmpty(recoveryDir))
            {
                StartRecovery();
                return;
            }
            OpenReport();
        }

        private static bool HasReusableRaw(string directory)
        {
            if (string.IsNullOrWhiteSpace(directory))
            {
                return false;
            }
            return File.Exists(Path.Combine(directory, "raw", "home.json"))
                && File.Exists(Path.Combine(directory, "raw", "overview.json"));
        }

        private void StartRecovery()
        {
            if (isRunning || !HasReusableRaw(recoveryDir))
            {
                recoveryDir = null;
                reportButton.Text = "打开最近报告";
                return;
            }
            string directory = recoveryDir;
            recoveryDir = null;
            reportButton.Text = "打开最近报告";
            reportButton.Enabled = false;
            primaryButton.Enabled = false;
            string stamp = DateTime.Now.ToString("yyyyMMdd-HHmmss");
            currentRunDir = directory;
            currentLogPath = Path.Combine(logsDir, "launcher-recovery-" + stamp + ".log");
            profileDir = Path.Combine(profilesRoot, "reuse-" + stamp + "-" + Guid.NewGuid().ToString("N").Substring(0, 8));
            Directory.CreateDirectory(profileDir);
            lastProgress = 71;
            lastState = "";
            lastPhase = "";
            lastDetail = "";
            setupOpened = false;
            stopRequested = false;
            stageUrl = null;
            reportUrl = null;
            isRunning = true;
            AppendLog("================================================================");
            AppendLog("复用已有原始数据，不重新打开抖音扫码：" + currentRunDir);
            UpdateVisual(
                "正在复用原始数据",
                "重新执行数据标准化",
                "已跳过扫码和浏览器采集，使用本机保存的原始快照；有官方30天导出时也会一并接入。",
                71,
                1,
                Palette.Lime
            );
            LaunchFlowProcess(true);
        }

        private static string Quote(string value)
        {
            return "\"" + value + "\"";
        }

        private void HandleProcessLine(string line, bool errorLine)
        {
            if (IsDisposed)
            {
                return;
            }
            try
            {
                if (InvokeRequired)
                {
                    BeginInvoke(new Action<string, bool>(HandleProcessLine), line, errorLine);
                    return;
                }
            }
            catch
            {
                return;
            }

            AppendLog((errorLine ? "[stderr] " : "") + line);
            if (errorLine)
            {
                return;
            }

            if (line.StartsWith("[setup] DeepSeek setup page:", StringComparison.OrdinalIgnoreCase))
            {
                setupOpened = true;
                stageRail.CurrentStage = 0;
                UpdateVisual(
                    "等待连接",
                    "填写 DeepSeek API Key",
                    "配置页已经打开。Key 通过测试后才会加密保存在当前 Windows 用户下。",
                    8,
                    0,
                    Palette.Lime
                );
                return;
            }

            const string livePrefix = "[stage] live page: ";
            if (line.StartsWith(livePrefix, StringComparison.OrdinalIgnoreCase))
            {
                stageUrl = line.Substring(livePrefix.Length).Trim();
                if (!setupOpened && !string.IsNullOrEmpty(stageUrl))
                {
                    OpenUrl(stageUrl);
                }
                if (reuseRawRun)
                {
                    stageRail.CurrentStage = 1;
                    UpdateVisual(
                        "正在复用原始数据",
                        "正在重新生成诊断报告",
                        "已跳过扫码和浏览器采集，将直接从原始快照生成标准化数据与最终报告。",
                        71,
                        1,
                        Palette.Lime
                    );
                    return;
                }
                stageRail.CurrentStage = 1;
                UpdateVisual(
                    "等待登录",
                    "请在 Edge 中扫码登录",
                    "账号本人扫码并在手机上确认后，扫描会自动开始。",
                    12,
                    1,
                    Palette.Lime
                );
                return;
            }

            if (line.IndexOf("\"status\": \"complete\"", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                Match reportMatch = Regex.Match(line, "\"stage_url\"\\s*:\\s*\"([^\"]+)\"");
                if (reportMatch.Success)
                {
                    reportUrl = reportMatch.Groups[1].Value;
                }
                MarkCompleted();
            }
        }

        private void FlowProcessExited(object sender, EventArgs e)
        {
            if (IsDisposed)
            {
                return;
            }
            int exitCode = -1;
            try
            {
                if (sender is Process)
                {
                    exitCode = ((Process)sender).ExitCode;
                }
            }
            catch
            {
            }
            try
            {
                if (InvokeRequired)
                {
                    BeginInvoke(new Action<int>(ProcessExitedOnUi), exitCode);
                    return;
                }
            }
            catch
            {
                return;
            }
            ProcessExitedOnUi(exitCode);
        }

        private void ProcessExitedOnUi(int exitCode)
        {
            statusTimer.Stop();
            if (stopRequested)
            {
                isRunning = false;
                primaryButton.Text = "重新诊断";
                primaryButton.Danger = false;
                primaryButton.Enabled = true;
                UpdateVisual(
                    "已停止",
                    "本次诊断已中止",
                    "可以重新开始；已有诊断记录仍保存在“打开诊断记录”中。",
                    lastProgress,
                    stageRail.CurrentStage,
                    Palette.Coral
                );
                return;
            }
            if (!string.IsNullOrEmpty(reportUrl) || lastState == "complete")
            {
                MarkCompleted();
                return;
            }
            if (exitCode == 0)
            {
                MarkCompleted();
                return;
            }

            isRunning = false;
            primaryButton.Text = "重新诊断";
            primaryButton.Danger = false;
            primaryButton.Enabled = true;
            ShowRunError(exitCode);
        }

        private void ShowRunError(int exitCode)
        {
            string phase = "诊断提前结束";
            string detail = "诊断程序已退出（代码 " + exitCode + "）。请查看运行日志，再重新开始。";
            try
            {
                string statusPath = Path.Combine(currentRunDir ?? "", "status.json");
                if (!string.IsNullOrWhiteSpace(currentRunDir) && File.Exists(statusPath))
                {
                    string raw = File.ReadAllText(statusPath, Encoding.UTF8);
                    JavaScriptSerializer serializer = new JavaScriptSerializer();
                    Dictionary<string, object> data =
                        serializer.Deserialize<Dictionary<string, object>>(raw);
                    if (data != null)
                    {
                        object phaseValue;
                        object detailValue;
                        if (data.TryGetValue("phase", out phaseValue) && phaseValue != null)
                        {
                            phase = Convert.ToString(phaseValue);
                        }
                        if (data.TryGetValue("detail", out detailValue) && detailValue != null)
                        {
                            detail = Convert.ToString(detailValue);
                        }
                    }
                }
            }
            catch (Exception ex)
            {
                AppendLog("读取失败状态出错：" + ex.Message);
            }
            SetError(phase, detail);
            if (HasReusableRaw(currentRunDir))
            {
                recoveryDir = currentRunDir;
                reportButton.Text = "复用原始数据";
                reportButton.Enabled = true;
            }
        }

        private void StatusTimerTick(object sender, EventArgs e)
        {
            if (string.IsNullOrEmpty(currentRunDir))
            {
                return;
            }
            string statusPath = Path.Combine(currentRunDir, "status.json");
            if (!File.Exists(statusPath))
            {
                return;
            }
            try
            {
                string raw;
                using (FileStream stream = new FileStream(statusPath, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                using (StreamReader reader = new StreamReader(stream, Encoding.UTF8))
                {
                    raw = reader.ReadToEnd();
                }
                JavaScriptSerializer serializer = new JavaScriptSerializer();
                Dictionary<string, object> data = serializer.Deserialize<Dictionary<string, object>>(raw);
                if (data == null)
                {
                    return;
                }
                string state = GetText(data, "state");
                int progress = GetInt(data, "progress");
                string phase = GetText(data, "phase");
                string detail = GetText(data, "detail");
                if (state == lastState && progress == lastProgress && phase == lastPhase && detail == lastDetail)
                {
                    return;
                }
                lastState = state;
                lastProgress = progress;
                lastPhase = phase;
                lastDetail = detail;

                if (state == "complete")
                {
                    MarkCompleted();
                    return;
                }

                Color accent = Palette.Lime;
                string label = "正在扫描";
                int stage = progress < 12 ? 0 : (progress < 35 ? 1 : (progress < 94 ? 2 : 3));
                if (state == "waiting")
                {
                    label = "等待登录";
                    stage = 1;
                    progress = Math.Max(progress, 12);
                }
                else if (state == "needs_export")
                {
                    label = "等待 30 天导出表";
                    stage = 2;
                    accent = Palette.Amber;
                }
                else if (state == "error")
                {
                    label = "诊断中断";
                    accent = Palette.Coral;
                }
                UpdateVisual(label, phase, detail, progress, stage, accent);
            }
            catch (IOException)
            {
            }
            catch (Exception ex)
            {
                AppendLog("读取状态失败：" + ex.Message);
            }
        }

        private static string GetText(Dictionary<string, object> data, string key)
        {
            object value;
            if (data.TryGetValue(key, out value) && value != null)
            {
                return Convert.ToString(value);
            }
            return "";
        }

        private static int GetInt(Dictionary<string, object> data, string key)
        {
            object value;
            if (data.TryGetValue(key, out value) && value != null)
            {
                int parsed;
                if (int.TryParse(Convert.ToString(value), out parsed))
                {
                    return Math.Max(0, Math.Min(100, parsed));
                }
            }
            return 0;
        }

        private void MarkCompleted()
        {
            isRunning = false;
            statusTimer.Stop();
            if (string.IsNullOrEmpty(reportUrl) && !string.IsNullOrEmpty(stageUrl))
            {
                reportUrl = stageUrl.TrimEnd('/') + "/report/index.html?reveal=1";
            }
            primaryButton.Text = "扫描新账号";
            primaryButton.Danger = false;
            primaryButton.Enabled = true;
            recoveryDir = null;
            reuseRawRun = false;
            reportButton.Text = "打开最近报告";
            reportButton.Enabled = true;
            stageRail.CurrentStage = 3;
            stageRail.Completed = true;
            UpdateVisual(
                "诊断完成",
                "账号报告已经生成",
                "最终驾驶舱已打开；点击“扫描新账号”会换用全新浏览器会话并重新扫码，DeepSeek 配置保持不变。",
                100,
                3,
                Palette.Mint
            );
        }

        private void SetError(string phase, string detail)
        {
            isRunning = false;
            primaryButton.Text = "重新诊断";
            primaryButton.Danger = false;
            primaryButton.Enabled = true;
            UpdateVisual("启动或流程出错", phase, detail, lastProgress, stageRail.CurrentStage, Palette.Coral);
        }

        private void ResetToReady()
        {
            primaryButton.Text = "开始诊断";
            primaryButton.Danger = false;
            primaryButton.Enabled = true;
            stageRail.CurrentStage = -1;
            stageRail.Completed = false;
            UpdateVisual(
                "准备就绪",
                "等待开始",
                "点击“开始诊断”，桌面版会自动处理首次配置、扫码登录、数据采集和报告生成。",
                0,
                -1,
                Palette.Lime
            );
        }

        private void UpdateVisual(
            string status,
            string phase,
            string detail,
            int progress,
            int stage,
            Color accent)
        {
            statusPanel.StatusText = status;
            statusPanel.PhaseText = string.IsNullOrEmpty(phase) ? "处理中" : phase;
            statusPanel.DetailText = detail ?? "";
            statusPanel.ProgressValue = progress;
            statusPanel.AccentColor = accent;
            stageRail.CurrentStage = stage;
            if (progress >= 100)
            {
                stageRail.Completed = true;
            }
        }

        private void StopFlow()
        {
            stopRequested = true;
            primaryButton.Enabled = false;
            statusTimer.Stop();
            UpdateVisual(
                "正在停止",
                "中止当前任务",
                "关闭浏览器采集进程并保留已经生成的本机记录。",
                lastProgress,
                stageRail.CurrentStage,
                Palette.Coral
            );
            Process startingProcess = null;
            lock (processLock)
            {
                startingProcess = preflightProcess;
                preflightProcess = null;
            }
            if (startingProcess != null)
            {
                try
                {
                    if (!startingProcess.HasExited)
                    {
                        KillProcessTree(startingProcess.Id);
                    }
                }
                catch
                {
                }
            }
            if (flowProcess != null)
            {
                try
                {
                    if (jobHandle != IntPtr.Zero)
                    {
                        TerminateJobObject(jobHandle, 1);
                    }
                    else if (!flowProcess.HasExited)
                    {
                        KillProcessTree(flowProcess.Id);
                    }
                }
                catch (Exception ex)
                {
                    AppendLog("停止失败：" + ex.Message);
                }
            }
            if (!IsDisposed)
            {
                ProcessExitedOnUi(-1);
                if (primaryButton.Enabled)
                {
                    primaryButton.Focus();
                }
            }
        }

        private void CreateJobForRun()
        {
            if (jobHandle != IntPtr.Zero)
            {
                CloseHandle(jobHandle);
                jobHandle = IntPtr.Zero;
            }
            IntPtr job = CreateJobObject(IntPtr.Zero, null);
            if (job == IntPtr.Zero)
            {
                return;
            }
            JobObjectExtendedLimitInformation info = new JobObjectExtendedLimitInformation();
            info.BasicLimitInformation.LimitFlags = JobObjectLimitKillOnJobClose;
            uint length = (uint)Marshal.SizeOf(typeof(JobObjectExtendedLimitInformation));
            if (SetInformationJobObject(job, JobObjectExtendedLimitInformationClass, ref info, length))
            {
                jobHandle = job;
            }
            else
            {
                CloseHandle(job);
            }
        }

        private static void KillProcessTree(int processId)
        {
            try
            {
                ProcessStartInfo info = new ProcessStartInfo();
                info.FileName = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "taskkill.exe");
                info.Arguments = "/PID " + processId + " /T /F";
                info.UseShellExecute = false;
                info.CreateNoWindow = true;
                info.RedirectStandardOutput = true;
                info.RedirectStandardError = true;
                using (Process killer = Process.Start(info))
                {
                    if (killer != null)
                    {
                        killer.WaitForExit(1500);
                    }
                }
            }
            catch
            {
                try
                {
                    Process process = Process.GetProcessById(processId);
                    process.Kill();
                }
                catch
                {
                }
            }
        }

        private void OpenReport()
        {
            if (!string.IsNullOrEmpty(reportUrl))
            {
                OpenUrl(reportUrl);
                return;
            }
            string latest = FindLatestReport();
            if (string.IsNullOrEmpty(latest))
            {
                UpdateVisual(
                    "还没有报告",
                    "先完成一次账号诊断",
                    "点击“开始诊断”，完成的报告会自动出现在这里。",
                    0,
                    -1,
                    Palette.Lime
                );
                return;
            }
            try
            {
                Process.Start(new ProcessStartInfo(latest) { UseShellExecute = true });
            }
            catch (Exception ex)
            {
                AppendLog("打开报告失败：" + ex.Message);
                SetError("无法打开报告", "请从“打开诊断记录”进入 report\\index.html。");
            }
        }

        private void OpenRecords()
        {
            try
            {
                Directory.CreateDirectory(documentsRoot);
                Process.Start(new ProcessStartInfo("explorer.exe", Quote(documentsRoot)) { UseShellExecute = true });
            }
            catch (Exception ex)
            {
                AppendLog("打开诊断记录失败：" + ex.Message);
                SetError("无法打开记录目录", ex.Message);
            }
        }

        private void OpenLog()
        {
            try
            {
                if (!string.IsNullOrEmpty(currentLogPath) && File.Exists(currentLogPath))
                {
                    Process.Start(new ProcessStartInfo("notepad.exe", Quote(currentLogPath)) { UseShellExecute = true });
                    return;
                }
                Directory.CreateDirectory(logsDir);
                Process.Start(new ProcessStartInfo("explorer.exe", Quote(logsDir)) { UseShellExecute = true });
            }
            catch (Exception ex)
            {
                MessageBox.Show(
                    "无法打开日志：" + ex.Message,
                    "观势台",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Warning
                );
            }
        }

        private string FindLatestReport()
        {
            if (!Directory.Exists(documentsRoot))
            {
                return null;
            }
            try
            {
                string[] directories = Directory.GetDirectories(documentsRoot);
                Array.Sort(directories);
                Array.Reverse(directories);
                for (int i = 0; i < directories.Length; i++)
                {
                    string candidate = Path.Combine(directories[i], "report", "index.html");
                    if (File.Exists(candidate))
                    {
                        return candidate;
                    }
                }
            }
            catch
            {
            }
            return null;
        }

        private string FindLatestActionableRun(out bool needsRecovery)
        {
            needsRecovery = false;
            if (!Directory.Exists(documentsRoot))
            {
                return null;
            }
            try
            {
                string[] directories = Directory.GetDirectories(documentsRoot);
                Array.Sort(directories);
                Array.Reverse(directories);
                for (int i = 0; i < directories.Length; i++)
                {
                    string report = Path.Combine(directories[i], "report", "index.html");
                    if (File.Exists(report))
                    {
                        return directories[i];
                    }
                    if (HasReusableRaw(directories[i]))
                    {
                        needsRecovery = true;
                        return directories[i];
                    }
                }
            }
            catch
            {
            }
            return null;
        }

        private void AppendLog(string line)
        {
            if (string.IsNullOrEmpty(currentLogPath))
            {
                return;
            }
            try
            {
                lock (logLock)
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(currentLogPath));
                    File.AppendAllText(
                        currentLogPath,
                        "[" + DateTime.Now.ToString("HH:mm:ss") + "] " + line + Environment.NewLine,
                        new UTF8Encoding(false)
                    );
                }
            }
            catch
            {
            }
        }

        private static string FirstLine(string value)
        {
            if (string.IsNullOrEmpty(value))
            {
                return "";
            }
            using (StringReader reader = new StringReader(value))
            {
                string line = reader.ReadLine();
                return line == null ? "" : line.Trim();
            }
        }

        private static void OpenUrl(string url)
        {
            try
            {
                Process.Start(new ProcessStartInfo(url) { UseShellExecute = true });
            }
            catch
            {
            }
        }

        private void HandleFormClosing(object sender, FormClosingEventArgs e)
        {
            if (isRunning && !stopRequested)
            {
                DialogResult answer = MessageBox.Show(
                    "本次诊断仍在进行。关闭窗口会停止扫描，确定关闭吗？",
                    "观势台",
                    MessageBoxButtons.YesNo,
                    MessageBoxIcon.Question,
                    MessageBoxDefaultButton.Button2
                );
                if (answer != DialogResult.Yes)
                {
                    e.Cancel = true;
                    return;
                }
                StopFlow();
            }
        }

        private void HandleFormClosed(object sender, FormClosedEventArgs e)
        {
            statusTimer.Stop();
            statusTimer.Dispose();
            Process startingProcess = null;
            lock (processLock)
            {
                startingProcess = preflightProcess;
                preflightProcess = null;
            }
            if (startingProcess != null)
            {
                try
                {
                    if (!startingProcess.HasExited)
                    {
                        KillProcessTree(startingProcess.Id);
                    }
                }
                catch
                {
                }
            }
            if (flowProcess != null)
            {
                try
                {
                    if (jobHandle != IntPtr.Zero)
                    {
                        TerminateJobObject(jobHandle, 1);
                    }
                    else if (!flowProcess.HasExited)
                    {
                        KillProcessTree(flowProcess.Id);
                    }
                }
                catch
                {
                }
                flowProcess.Dispose();
                flowProcess = null;
            }
            if (jobHandle != IntPtr.Zero)
            {
                CloseHandle(jobHandle);
                jobHandle = IntPtr.Zero;
            }
            if (badgeImage != null)
            {
                badgeImage.Dispose();
                badgeImage = null;
            }
            brandFont.Dispose();
            brandSubFont.Dispose();
            headlineFont.Dispose();
            subheadFont.Dispose();
            badgeFont.Dispose();
            footerFont.Dispose();
        }
    }
}
