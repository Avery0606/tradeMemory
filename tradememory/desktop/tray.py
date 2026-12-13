"""Native notification menu. Dimensions are logical pixels at 96 DPI."""


class TrayMenu:
    def __init__(self, form, on_click):
        from System.Drawing import Font, GraphicsUnit, Size
        from System.Windows.Forms import (ContextMenuStrip, SystemInformation,
                                          ToolStripMenuItem, ToolStripSeparator)

        self.control = menu = ContextMenuStrip()
        menu.ShowImageMargin = False
        graphics = form.CreateGraphics()
        self.scale = graphics.DpiX / 96
        graphics.Dispose()
        px = self.px
        menu.AutoSize = False

        self.symbols = Font("Segoe MDL2 Assets", px(16), GraphicsUnit.Pixel)
        self.label = Font("Microsoft YaHei UI", px(14), GraphicsUnit.Pixel)
        menu.Font = self.label
        for title, action, glyph in (
            ("打开", "open", "\ue8a7"),
            ("新对话", "chat", "\ue70f"),
            ("记一单", "trade", "\ue710"),
            ("", "", ""),
            ("复盘库", "journal", "\ue8f1"),
            ("交易策略", "strategy", "\ue736"),
            ("设置", "settings", "\ue713"),
            ("", "", ""),
            ("退出", "exit", "\ue7e8"),
        ):
            item = ToolStripMenuItem(title) if title else ToolStripSeparator()
            item.AutoSize = False
            item.Size = Size(px(174), px(36 if title else 9))
            if title:
                item.Name = action
                item.Tag = glyph
                item.Click += on_click
            if not SystemInformation.HighContrast:
                item.Paint += self.paint
            menu.Items.Add(item)

        # ContextMenuStrip otherwise measures only the native text, clipping custom content.
        menu.Size = Size(px(174), sum(i.Height for i in menu.Items) + menu.Padding.Vertical)

    def px(self, value):
        return round(value * self.scale)

    def paint(self, item, event):
        from System.Drawing import Brushes, Color, Pens, Rectangle, SolidBrush
        from System.Windows.Forms import TextFormatFlags as Flags, TextRenderer

        px = self.px
        g = event.Graphics
        g.FillRectangle(Brushes.White, 0, 0, item.Width, item.Height)
        if not item.Text:
            y = item.Height // 2
            g.DrawLine(Pens.Gainsboro, px(12), y, item.Width - px(12), y)
            return

        danger = item.Name == "exit" and item.Selected
        if item.Selected:
            brush = SolidBrush(Color.FromArgb(255, 239, 238) if danger else Color.FromArgb(239, 242, 246))
            g.FillRectangle(brush, px(5), 0, item.Width - px(10), item.Height)
            brush.Dispose()
        ink = Color.FromArgb(188, 45, 40) if danger else Color.FromArgb(31, 35, 41)
        muted = ink if item.Selected else Color.FromArgb(93, 102, 115)
        flags = Flags.VerticalCenter | Flags.SingleLine | Flags.NoPadding
        TextRenderer.DrawText(g, item.Tag, self.symbols, Rectangle(px(10), 0, px(22), item.Height),
                              muted, flags | Flags.HorizontalCenter)
        TextRenderer.DrawText(g, item.Text, self.label, Rectangle(px(42), 0, item.Width - px(48), item.Height),
                              ink, flags)

    def dispose(self):
        self.control.Dispose()
        self.symbols.Dispose()
        self.label.Dispose()
