#include "vn_engine.hpp"

#include "soft_ui.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <string>
#include <vector>

namespace lr {
namespace {

constexpr int kScreenW = 480;
constexpr int kScreenH = 272;

void fill(SDL_Renderer *r, int x, int y, int w, int h, std::uint8_t cr, std::uint8_t cg, std::uint8_t cb,
          std::uint8_t ca) {
    SDL_Rect rect{x, y, w, h};
    SDL_SetRenderDrawColor(r, cr, cg, cb, ca);
    SDL_RenderFillRect(r, &rect);
}

std::string lower_str(std::string s) {
    for (char &c : s)
        c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}

std::size_t utf8_snap_len(const std::string &s, std::size_t budget) {
    if (budget >= s.size())
        return s.size();
    std::size_t n = budget;
    while (n > 0 && (static_cast<unsigned char>(s[n]) & 0xC0u) == 0x80u)
        --n;
    return n;
}

Rgba character_dialogue_color(const std::string &speaker, bool dark_bg, Rgba fallback) {
    if (speaker.empty())
        return fallback;
    const std::string s = lower_str(speaker);
    if (s.find("sora") != std::string::npos)
        return dark_bg ? Rgba{222, 228, 255, 255} : Rgba{64, 72, 138, 255};
    if (s.find("nao") != std::string::npos)
        return dark_bg ? Rgba{194, 228, 255, 255} : Rgba{36, 98, 158, 255};
    if (s.find("akira") != std::string::npos)
        return dark_bg ? Rgba{255, 222, 186, 255} : Rgba{152, 88, 32, 255};
    if (s.find("kazuha") != std::string::npos)
        return dark_bg ? Rgba{232, 206, 255, 255} : Rgba{108, 60, 148, 255};
    if (s.find("motoka") != std::string::npos)
        return dark_bg ? Rgba{204, 242, 212, 255} : Rgba{42, 118, 74, 255};
    if (s.find("ryouhei") != std::string::npos)
        return dark_bg ? Rgba{200, 218, 236, 255} : Rgba{56, 82, 112, 255};
    if (s.find("yahiro") != std::string::npos)
        return dark_bg ? Rgba{248, 204, 212, 255} : Rgba{142, 54, 78, 255};
    if (s.find("kozue") != std::string::npos || s.find("class rep") != std::string::npos)
        return dark_bg ? Rgba{198, 236, 224, 255} : Rgba{34, 112, 92, 255};
    return fallback;
}

} // namespace

void VnEngine::render_choices(float elapsed) const {
    (void)elapsed;
    if (pending_choices_.empty())
        return;
    SoftText &st = soft_text();
    const int count = static_cast<int>(pending_choices_.size());
    const int bw = 444;
    const int gap = 9;
    const int x = (kScreenW - bw) / 2;
    const int text_max_w = bw - 64;

    struct Layout {
        std::vector<std::string> lines;
        int font_sz{};
        int line_h{};
        int bh{};
    };
    std::vector<Layout> layouts(static_cast<std::size_t>(count));
    int total_h = 0;
    for (int i = 0; i < count; ++i) {
        const std::string &lbl = pending_choices_[static_cast<std::size_t>(i)].text;
        Layout &ly = layouts[static_cast<std::size_t>(i)];
        ly.font_sz = 11;
        ly.line_h = 14;
        ly.lines = st.wrap_px(lbl, text_max_w, ly.font_sz, FontKind::Body);
        if (ly.lines.size() > 1u) {
            ly.font_sz = 10;
            ly.line_h = 13;
            ly.lines = st.wrap_px(lbl, text_max_w, ly.font_sz, FontKind::Body);
        }
        if (ly.lines.empty())
            ly.lines.push_back(lbl);
        const int max_lines = (count >= 3) ? 4 : 5;
        if (static_cast<int>(ly.lines.size()) > max_lines) {
            ly.lines.resize(static_cast<std::size_t>(max_lines));
        }
        ly.bh = std::max(32, 12 + static_cast<int>(ly.lines.size()) * ly.line_h);
        total_h += ly.bh;
        if (i > 0)
            total_h += gap;
    }

    const int max_stack_h = kScreenH - 42;
    int start_y = (224 - total_h) / 2;
    if (start_y + total_h > max_stack_h)
        start_y = max_stack_h - total_h;
    if (start_y < 10)
        start_y = 10;

    ui_fill(renderer_, 0, 0, kScreenW, kScreenH, light_theme_ ? Rgba{18, 24, 46, 92} : Rgba{18, 24, 46, 92});
    int cur_y = start_y;
    for (int i = 0; i < count; ++i) {
        const bool sel = (i == choice_sel_);
        const Layout &ly = layouts[static_cast<std::size_t>(i)];
        const int y = cur_y;
        if (light_theme_) {
            const Rgba bg = sel ? Rgba{72, 122, 210, 238} : Rgba{252, 253, 255, 228};
            const Rgba outer = sel ? Rgba{255, 255, 255, 240} : Rgba{112, 152, 222, 225};
            const Rgba inner = sel ? Rgba{210, 230, 255, 165} : Rgba{180, 204, 242, 130};
            ui_draw_double_card(renderer_, x, y, bw, ly.bh, 12, bg, outer, inner, {28, 56, 118, 62});
            if (sel) {
                ui_draw_ribbon_bow(renderer_, x + 18, y + ly.bh / 2, {255, 255, 255, 220},
                                   {198, 222, 255, 255});
                ui_draw_ribbon_bow(renderer_, x + bw - 18, y + ly.bh / 2, {255, 255, 255, 220},
                                   {198, 222, 255, 255});
            }
        } else {
            const Rgba bg = sel ? Rgba{64, 70, 126, 238} : Rgba{24, 26, 54, 226};
            const Rgba outer = sel ? Rgba{244, 218, 162, 235} : Rgba{152, 168, 222, 195};
            const Rgba inner = sel ? Rgba{244, 218, 162, 120} : Rgba{136, 142, 200, 90};
            ui_draw_double_card(renderer_, x, y, bw, ly.bh, 12, bg, outer, inner, {8, 8, 24, 96});
            if (sel) {
                ui_draw_ribbon_bow(renderer_, x + 18, y + ly.bh / 2, {244, 218, 162, 235},
                                   {255, 248, 232, 255});
                ui_draw_ribbon_bow(renderer_, x + bw - 18, y + ly.bh / 2, {244, 218, 162, 235},
                                   {255, 248, 232, 255});
            }
        }
        const Rgba txt_c = (light_theme_ && !sel) ? Rgba{42, 48, 68, 255} : Rgba{252, 253, 255, 255};
        const int block_h = static_cast<int>(ly.lines.size()) * ly.line_h;
        int ty = y + (ly.bh - block_h) / 2;
        for (const std::string &ln : ly.lines) {
            st.draw_center(x + bw / 2, ty, ln, txt_c, ly.font_sz, FontKind::Body);
            ty += ly.line_h;
        }
        cur_y += ly.bh + gap;
    }

    const int hint_y = std::min(kScreenH - 24, start_y + total_h + 10);
    ui_fill_round_rect(renderer_, kScreenW / 2 - 96, hint_y, 192, 19, 9, {22, 32, 62, 172});
    st.draw_center(kScreenW / 2, hint_y + 3, "Up / Down: Choose    Confirm: Pick", {248, 250, 255, 255}, 10,
                   FontKind::Body);
}

void VnEngine::render_backlog() const {
    SoftText &st = soft_text();
    const Rgba bg = light_theme_ ? Rgba{250, 252, 255, 238} : Rgba{20, 22, 48, 238};
    const Rgba outer = light_theme_ ? Rgba{94, 138, 214, 230} : Rgba{176, 168, 232, 218};
    const Rgba inner = light_theme_ ? Rgba{168, 196, 240, 145} : Rgba{132, 138, 198, 95};
    const Rgba title_c = light_theme_ ? Rgba{58, 98, 184, 255} : Rgba{244, 218, 162, 255};
    const Rgba txt_c = light_theme_ ? Rgba{42, 48, 68, 255} : Rgba{242, 240, 252, 255};
    const Rgba muted_c = light_theme_ ? Rgba{92, 108, 144, 255} : Rgba{182, 180, 212, 255};
    const Rgba line_c = light_theme_ ? Rgba{172, 198, 238, 180} : Rgba{112, 118, 176, 145};
    const Rgba sel_bg = light_theme_ ? Rgba{216, 230, 254, 220} : Rgba{64, 70, 126, 210};

    ui_draw_double_card(renderer_, 12, 10, kScreenW - 24, kScreenH - 20, 12, bg, outer, inner,
                        {14, 16, 36, 95});
    ui_draw_ribbon_bow(renderer_, 32, 25, title_c,
                       light_theme_ ? Rgba{255, 255, 255, 255} : Rgba{255, 248, 232, 255});
    st.draw(46, 16, "Backlog", title_c, 15, FontKind::Title);
    ui_draw_prompt_bar(renderer_, 206, 25,
                       {
                           {ButtonIcon::Dpad, "Select"},
                           {ButtonIcon::Cross, "Jump/Voice"},
                           {ButtonIcon::Circle, "Close"},
                       },
                       muted_c, 10, 12);
    ui_draw_lace_divider(renderer_, 24, 37, kScreenW - 48, line_c, outer);

    if (backlog_.empty()) {
        st.draw_center(kScreenW / 2, 122, "No dialogue lines yet.", muted_c, 12, FontKind::Body);
        return;
    }

    const int n = static_cast<int>(backlog_.size());
    const int win_end = std::min(n, std::max(4, backlog_sel_ + 2));
    const int win_start = std::max(0, win_end - 4);
    int y = 44;
    for (int i = win_start; i < win_end && y < kScreenH - 28; ++i) {
        const BacklogEntry &e = backlog_[static_cast<std::size_t>(i)];
        const bool is_sel = (i == backlog_sel_);
        const auto lines = st.wrap_px(e.line, kScreenW - 78, 11, FontKind::Body);
        const int shown_lines = std::min<int>(static_cast<int>(lines.size()), 2);
        const int block_h = (e.speaker.empty() ? 4 : 18) + shown_lines * 13 + 4;
        if (is_sel)
            ui_fill_round_rect(renderer_, 24, y - 2, kScreenW - 48, block_h, 8, sel_bg);
        if (!e.speaker.empty()) {
            ui_draw_diamond(renderer_, 32, y + 7, 2, title_c);
            st.draw(40, y, e.speaker + (e.voice.empty() ? "" : "  [Voice]"), title_c, 11, FontKind::Body);
            y += 14;
        }
        for (int li = 0; li < shown_lines && y < kScreenH - 24; ++li) {
            st.draw(40, y, lines[static_cast<std::size_t>(li)], txt_c, 11, FontKind::Body);
            y += 13;
        }
        if (i + 1 < win_end && y < kScreenH - 36) {
            ui_draw_lace_divider(renderer_, 32, y + 5, kScreenW - 64, line_c, muted_c);
        }
        y += 11;
    }
}

void VnEngine::render_quick_bar(const UiTheme &theme) const {
    if (!textbox_prefs_.show_quick_bar)
        return;
    const TextBoxPalette pal = resolve_textbox_palette(theme, textbox_prefs_);
    const Rgba bg = pal.dark_bg ? Rgba{16, 20, 44, 212} : Rgba{250, 252, 255, 224};
    const Rgba out = pal.dark_bg ? Rgba{160, 162, 220, 175} : Rgba{106, 148, 216, 195};
    const Rgba idle = pal.dark_bg ? Rgba{236, 238, 252, 248} : Rgba{40, 56, 94, 248};
    const int w = 456, h = 15;
    const int x = (kScreenW - w) / 2;
    const int y = kScreenH - 15;
    ui_fill_round_rect(renderer_, x, y, w, h, 7, bg);
    ui_stroke_round_rect(renderer_, x, y, w, h, 7, out);

    auto bind_icon = [](PspBindId id) -> ButtonIcon {
        switch (id) {
        case PspBindId::Cross:
            return ButtonIcon::Cross;
        case PspBindId::Circle:
            return ButtonIcon::Circle;
        case PspBindId::Triangle:
            return ButtonIcon::Triangle;
        case PspBindId::Square:
            return ButtonIcon::Square;
        case PspBindId::LTrigger:
            return ButtonIcon::L;
        case PspBindId::RTrigger:
            return ButtonIcon::R;
        case PspBindId::Start:
            return ButtonIcon::Start;
        case PspBindId::Select:
            return ButtonIcon::Select;
        default:
            return ButtonIcon::Cross;
        }
    };

    // Reflect live remapped Controls settings so the legend always matches actual buttons.
    std::vector<PromptItem> items = {
        {ButtonIcon::Arrows, "Back/Skip"},
        {ButtonIcon::Dpad, "Voice"},
        {bind_icon(ctrl_prefs_.backlog), "Log"},
        {bind_icon(ctrl_prefs_.hide_ui), "UI"},
        {bind_icon(ctrl_prefs_.auto_mode), auto_mode_ ? "AUTO*" : "Auto"},
        {ButtonIcon::LR, "Scene"},
        {bind_icon(ctrl_prefs_.cancel), "Menu"},
    };
    ui_draw_prompt_bar_center(renderer_, kScreenW / 2, y + h / 2, items, idle, 8, 8);
}

void draw_styled_textbox(SDL_Renderer *r, const UiTheme &theme, const TextBoxPrefs &prefs,
                         const std::string &speaker, const std::string &text, float elapsed,
                         bool show_advance_prompt, bool is_end_msg, std::size_t visible_chars) {
    SoftText &st = soft_text();
    struct BypassGuiFontGuard {
        SoftText &s;
        explicit BypassGuiFontGuard(SoftText &st_) : s(st_) { s.set_bypass_gui_font(true); }
        ~BypassGuiFontGuard() { s.set_bypass_gui_font(false); }
    } bypass_guard(st);
    const TextBoxPalette pal = resolve_textbox_palette(theme, prefs);
    const FontKind body_kind = display_font_kind(prefs.display_font);
    const Rgba line_color =
        prefs.color_text ? character_dialogue_color(speaker, pal.dark_bg, pal.text) : pal.text;

    int bw = 456, bh = 80, font_sz = 12, line_h = 16, max_lines = 4;
    if (prefs.size == BoxSizeId::Compact) {
        bw = 440;
        bh = 62;
        font_sz = 11;
        line_h = 14;
        max_lines = 3;
    } else if (prefs.size == BoxSizeId::Large) {
        bw = 464;
        bh = 98;
        font_sz = 13;
        line_h = 17;
        max_lines = 5;
    }
    if (prefs.gui_font_scale >= 2) {
        line_h += 1;
        bh += max_lines;
    }

    if (prefs.style == BoxStyleId::Original) {
        // Authentic Haruka na Sora PC dialogue strip: frosted sky-blue gradient, speaker name + tiny
        // speaker icon INSIDE top-left, subtle close 'x' top-right, and teal-blue return arrow.
        const bool is_43 = (prefs.aspect_mode == 0);
        bw = is_43 ? 350 : 460;
        const int pad_x = 12;
        const int sp_offset = speaker.empty() ? ((prefs.size == BoxSizeId::Compact) ? 9 : 11) : 21;
        const int max_vis_lines = std::max(max_lines, 7);
        const std::vector<std::string> lines =
            is_end_msg ? std::vector<std::string>{} : st.wrap_px(text, bw - pad_x * 2 - 14, font_sz, body_kind);
        const int shown_lines = is_end_msg
                                    ? 2
                                    : std::max(1, std::min(static_cast<int>(lines.size()), max_vis_lines));
        const int base_bh = (prefs.size == BoxSizeId::Compact) ? 58 : ((prefs.size == BoxSizeId::Large) ? 88 : 74);
        bh = std::max(base_bh, sp_offset + shown_lines * line_h + 6);
        const int bx = (kScreenW - bw) / 2;
        const int by = kScreenH - bh - (prefs.show_quick_bar ? 15 : 4);
        const int top_a = std::max(70, std::min(235, prefs.opacity_pct * 195 / 100));
        const int bot_a = std::max(45, std::min(215, prefs.opacity_pct * 145 / 100));
        constexpr int kRad = 7;
        const int top_rows = std::min(kRad, bh);
        for (int row = 0; row < top_rows; ++row) {
            const float t = (bh > 1) ? static_cast<float>(row) / static_cast<float>(bh - 1) : 0.f;
            const std::uint8_t cr = static_cast<std::uint8_t>(142.f + (222.f - 142.f) * t);
            const std::uint8_t cg = static_cast<std::uint8_t>(178.f + (236.f - 178.f) * t);
            const std::uint8_t cb = static_cast<std::uint8_t>(198.f + (244.f - 198.f) * t);
            const std::uint8_t ca = static_cast<std::uint8_t>(top_a + (bot_a - top_a) * t);
            const float dy = static_cast<float>(kRad - row);
            const int inset =
                kRad - static_cast<int>(std::sqrt(std::max(0.f, static_cast<float>(kRad * kRad) - dy * dy)));
            ui_fill(r, bx + inset, by + row, bw - inset * 2, 1, {cr, cg, cb, ca});
        }
        const int body_h = bh - top_rows;
        if (body_h > 0) {
            constexpr int kBands = 10;
            for (int b = 0; b < kBands; ++b) {
                const int y0 = top_rows + (body_h * b) / kBands;
                const int y1 = top_rows + (body_h * (b + 1)) / kBands;
                if (y1 <= y0)
                    continue;
                const float mid = static_cast<float>(y0 + y1 - 1) * 0.5f;
                const float t = (bh > 1) ? mid / static_cast<float>(bh - 1) : 0.f;
                const std::uint8_t cr = static_cast<std::uint8_t>(142.f + (222.f - 142.f) * t);
                const std::uint8_t cg = static_cast<std::uint8_t>(178.f + (236.f - 178.f) * t);
                const std::uint8_t cb = static_cast<std::uint8_t>(198.f + (244.f - 198.f) * t);
                const std::uint8_t ca = static_cast<std::uint8_t>(top_a + (bot_a - top_a) * t);
                ui_fill(r, bx, by + y0, bw, y1 - y0, {cr, cg, cb, ca});
            }
        }
        // Soft glossy white top lip highlight matching the original PC window
        ui_fill(r, bx + kRad, by, bw - kRad * 2, 1,
                {246, 251, 255, static_cast<std::uint8_t>(std::min(220, top_a + 35))});
        ui_fill(r, bx + kRad, by + 1, bw - kRad * 2, 1,
                {226, 240, 248, static_cast<std::uint8_t>(top_a * 2 / 3)});
        // Subtle top-right close glyph matching PC box
        const int cx_x = bx + bw - 12;
        const int cx_y = by + 7;
        ui_fill(r, cx_x, cx_y, 7, 7, {54, 108, 134, 150});
        ui_fill(r, cx_x + 2, cx_y + 2, 3, 3, {246, 251, 255, 220});

        const Rgba pc_fill{255, 255, 255, 255};
        const Rgba pc_out{20, 28, 38, 248};
        int text_top = by + ((prefs.size == BoxSizeId::Compact) ? 9 : 11);
        if (!speaker.empty()) {
            const int ix = bx + pad_x;
            const int iy = by + 8;
            ui_fill(r, ix, iy + 2, 3, 4, {246, 251, 255, 235});
            ui_fill(r, ix + 3, iy + 1, 2, 6, {246, 251, 255, 235});
            ui_fill(r, ix + 6, iy + 2, 1, 4, {218, 242, 255, 200});
            const int sp_sz = std::max(10, font_sz - 1);
            st.draw_outlined(bx + pad_x + 11, by + 5, speaker, pc_fill, pc_out, sp_sz, FontKind::Title);
            text_top = by + 21;
        }

        if (is_end_msg) {
            st.draw_outlined(bx + pad_x, text_top + 2, "End of converted scenario.", pc_fill, pc_out,
                             font_sz, body_kind);
            st.draw_outlined(bx + pad_x, text_top + line_h + 4,
                             "Press Confirm for next scene, or Back for menu.", {228, 244, 255, 255}, pc_out,
                             std::max(10, font_sz - 1), body_kind);
        } else {
            std::size_t budget = visible_chars;
            for (int i = 0; i < static_cast<int>(lines.size()) && i < max_vis_lines; ++i) {
                if (budget == 0)
                    break;
                const std::string &full_line = lines[static_cast<std::size_t>(i)];
                const int ly = text_top + i * line_h;
                if (budget >= full_line.size()) {
                    budget -= full_line.size();
                    st.draw_outlined(bx + pad_x, ly, full_line, pc_fill, pc_out, font_sz, body_kind);
                } else {
                    const std::size_t snap = utf8_snap_len(full_line, budget);
                    const int clip_w = st.measure_width(full_line.substr(0, snap), font_sz, body_kind);
                    if (clip_w > 0) {
                        st.draw_outlined_clipped(bx + pad_x, ly, full_line, pc_fill, pc_out, clip_w, font_sz,
                                                 body_kind);
                    }
                    budget = 0;
                }
            }
        }

        if (show_advance_prompt) {
            const int ay = by + bh - 15 + static_cast<int>(std::sin(elapsed * 4.2f) * 1.5f);
            const int ax = bx + bw - 19;
            const Rgba arrow_c{42, 114, 144, 245};
            const Rgba arrow_rim{244, 250, 255, 235};
            // Minimal teal-blue return arrow (↵) mimicking the original PC textbox corner glyph
            ui_fill(r, ax + 6, ay - 3, 5, 9, arrow_rim);
            ui_fill(r, ax - 1, ay + 2, 12, 5, arrow_rim);
            ui_fill(r, ax + 7, ay - 2, 3, 7, arrow_c);
            ui_fill(r, ax + 1, ay + 3, 9, 3, arrow_c);
            ui_fill(r, ax - 2, ay + 1, 2, 7, arrow_rim);
            ui_fill(r, ax - 1, ay + 2, 3, 5, arrow_c);
        }
        return;
    }

    const int bx = (kScreenW - bw) / 2;
    const int by = kScreenH - bh - (prefs.show_quick_bar ? 15 : 4);

    const Rgba box_shadow = pal.dark_bg
                                ? Rgba{8, 8, 22, static_cast<std::uint8_t>(prefs.opacity_pct * 85 / 100)}
                                : Rgba{24, 48, 108, static_cast<std::uint8_t>(prefs.opacity_pct * 52 / 100)};
    ui_draw_double_card(r, bx, by, bw, bh, 12, pal.bg, pal.outer, pal.inner, box_shadow);
    ui_draw_ribbon_bow(r, bx + bw / 2, by, pal.outer,
                       pal.dark_bg ? Rgba{252, 244, 222, 255} : Rgba{255, 255, 255, 255});

    const bool soft_shadow = (prefs.opacity_pct <= 55);
    const Rgba txt_shadow = pal.dark_bg ? Rgba{0, 0, 0, 185} : Rgba{255, 255, 255, 195};

    if (!speaker.empty()) {
        const int sp_sz = std::max(11, font_sz);
        const int sw = std::max(84, st.measure_width(speaker, sp_sz, FontKind::Title) + 32);
        ui_fill_round_rect(r, bx + 10, by - 20, sw, 22, 10, pal.speaker_bg);
        ui_stroke_round_rect(r, bx + 10, by - 20, sw, 22, 10, pal.outer);
        ui_draw_diamond(r, bx + 22, by - 9, 3, pal.ribbon);
        st.draw(bx + 30, by - 16, speaker, prefs.color_text ? line_color : pal.speaker_text, sp_sz,
                FontKind::Title);
    }

    const int pad_x = 18;
    const int pad_y = (prefs.size == BoxSizeId::Compact) ? 10 : 12;
    if (is_end_msg) {
        st.draw_shadow(bx + pad_x, by + pad_y + 2, "End of converted scenario.", pal.text,
                       soft_shadow ? txt_shadow : Rgba{0, 0, 0, 0}, font_sz, body_kind);
        st.draw_shadow(bx + pad_x, by + pad_y + line_h + 4, "Press Confirm for next scene, or Back for menu.",
                       pal.speaker_text, soft_shadow ? txt_shadow : Rgba{0, 0, 0, 0},
                       std::max(10, font_sz - 1), body_kind);
    } else {
        // Render each full line ONCE to a single texture and clip horizontally for typewriter reveal!
        // Zero per-character TTF rasterization, zero cache thrash, zero flicker on PSP!
        const auto lines = st.wrap_px(text, bw - pad_x * 2, font_sz, body_kind);
        std::size_t budget = visible_chars;
        for (int i = 0; i < static_cast<int>(lines.size()) && i < max_lines; ++i) {
            if (budget == 0)
                break;
            const std::string &full_line = lines[static_cast<std::size_t>(i)];
            const int ly = by + pad_y + i * line_h;
            if (budget >= full_line.size()) {
                budget -= full_line.size();
                if (soft_shadow)
                    st.draw_shadow(bx + pad_x, ly, full_line, line_color, txt_shadow, font_sz, body_kind);
                else
                    st.draw(bx + pad_x, ly, full_line, line_color, font_sz, body_kind);
            } else {
                const std::size_t snap = utf8_snap_len(full_line, budget);
                const int clip_w = st.measure_width(full_line.substr(0, snap), font_sz, body_kind);
                if (clip_w > 0) {
                    if (soft_shadow) {
                        st.draw_shadow_clipped(bx + pad_x, ly, full_line, line_color, txt_shadow, clip_w,
                                               font_sz, body_kind);
                    } else {
                        st.draw_clipped(bx + pad_x, ly, full_line, line_color, clip_w, font_sz, body_kind);
                    }
                }
                budget = 0;
            }
        }
    }

    if (show_advance_prompt) {
        const float pulse = 0.45f + 0.55f * (0.5f + 0.5f * std::sin(elapsed * 4.2f));
        const int dy = static_cast<int>(std::sin(elapsed * 4.2f) * 1.5f);
        ui_draw_diamond(r, bx + bw - 16, by + bh - 14 + dy, 4,
                        {pal.accent.r, pal.accent.g, pal.accent.b, static_cast<std::uint8_t>(pulse * 255.f)});
    }
}

void VnEngine::render(float elapsed, bool paused) {
    last_elapsed_ = elapsed;
    if (!paused)
        tick_playtime(elapsed);

    // Smooth camera pan & zoom (clipped to 4:3 stage when Original 4:3 is active).
    int cam_dx = cam_to_x_, cam_dy = cam_to_y_;
    if (cam_start_ != -1.f) {
        if (cam_start_ < 0.f)
            cam_start_ = elapsed;
        const float ct = (elapsed - cam_start_) / std::max(0.05f, cam_dur_);
        if (ct >= 1.0f)
            cam_start_ = -1.f;
        else {
            const float ease = std::max(0.f, ct);
            cam_dx = cam_from_x_ + static_cast<int>((cam_to_x_ - cam_from_x_) * ease);
            cam_dy = cam_from_y_ + static_cast<int>((cam_to_y_ - cam_from_y_) * ease);
        }
    }
    float cam_zoom = cam_zoom_to_;
    if (cam_zoom_start_ != -1.f) {
        if (cam_zoom_start_ < 0.f)
            cam_zoom_start_ = elapsed;
        const float zt = (elapsed - cam_zoom_start_) / std::max(0.05f, cam_zoom_dur_);
        if (zt >= 1.0f)
            cam_zoom_start_ = -1.f;
        else
            cam_zoom = cam_zoom_from_ + (cam_zoom_to_ - cam_zoom_from_) * std::max(0.f, zt);
    }
    if (textbox_prefs_.screen_effects && shake_amp_ > 0) {
        if (shake_start_ < 0.f)
            shake_start_ = elapsed;
        const float st_t = (elapsed - shake_start_) / std::max(0.05f, shake_dur_);
        if (st_t >= 1.0f) {
            shake_amp_ = 0;
            shake_start_ = -1.f;
        } else {
            const float decay = 1.f - std::max(0.f, st_t);
            cam_dx += static_cast<int>(std::sin(elapsed * 62.f) * static_cast<float>(shake_amp_) * decay);
            cam_dy += static_cast<int>(std::cos(elapsed * 54.f) * static_cast<float>(shake_amp_) * decay * 0.6f);
        }
    }
    cam_zoom = std::max(1.0f, std::min(1.65f, cam_zoom));
    const int bg_margin = std::max(0, std::max(std::abs(cam_dx), std::abs(cam_dy)) + 4);

    // Stage geometry honoring Screen Mode (0=Original 4:3, 1=Cropped Fill, 2=Stretched)
    const int aspect_mode = textbox_prefs_.aspect_mode;
    const int stage_w = (aspect_mode == 0) ? 362 : kScreenW;
    const int stage_h = (aspect_mode == 1) ? 360 : kScreenH;
    const int stage_x = (kScreenW - stage_w) / 2;
    const int stage_y = (kScreenH - stage_h) / 2;
    const SDL_Rect stage_clip{stage_x, 0, stage_w, kScreenH};

    auto draw_bg_layer = [&](SDL_Texture *tex, bool is_solid, SDL_Color solid, std::uint8_t alpha) {
        const int dw = static_cast<int>(static_cast<float>(stage_w + bg_margin * 2) * cam_zoom);
        const int dh = static_cast<int>(static_cast<float>(stage_h + bg_margin * 2) * cam_zoom);
        const int dx = stage_x + (stage_w - dw) / 2 + cam_dx;
        const int dy = stage_y + (stage_h - dh) / 2 + cam_dy;
        SDL_Rect full{dx, dy, dw, dh};
        if (!is_solid && tex != nullptr) {
            SDL_SetTextureAlphaMod(tex, alpha);
            SDL_RenderCopy(renderer_, tex, nullptr, &full);
        } else {
            fill(renderer_, stage_x, 0, stage_w, kScreenH, solid.r, solid.g, solid.b, alpha);
        }
    };

    fill(renderer_, 0, 0, kScreenW, kScreenH, 0, 0, 0, 255);
    SDL_RenderSetClipRect(renderer_, &stage_clip);

    if (bg_fade_active_) {
        if (bg_fade_start_ < 0.f)
            bg_fade_start_ = elapsed;
        const float t = (elapsed - bg_fade_start_) / std::max(0.05f, bg_fade_dur_);
        if (t >= 1.0f) {
            clear_prev_bg();
            if (!blackout_)
                draw_bg_layer(bg_texture_, bg_is_solid_, bg_solid_, 255);
        } else {
            const float clamped = std::max(0.f, t);
            draw_bg_layer(prev_bg_texture_, prev_bg_is_solid_, prev_bg_solid_, 255);
            draw_bg_layer(bg_texture_, bg_is_solid_, bg_solid_, static_cast<std::uint8_t>(clamped * 255.f));
        }
    } else if (!blackout_) {
        draw_bg_layer(bg_texture_, bg_is_solid_, bg_solid_, 255);
    }

    if (!blackout_ && !bg_is_solid_) {
        // Count active sprites and check if multiple characters share x=0 (stacked at center).
        int active_count = 0;
        bool all_centered = true;
        for (const CharSlot &s : chars_) {
            if (s.texture == nullptr)
                continue;
            ++active_count;
            if (std::abs(s.x) > 20)
                all_centered = false;
        }
        int visible_idx = 0;
        const float char_fade_dur = 0.24f * effects_speed_mul(textbox_prefs_.effects_speed);
        for (std::size_t i = 0; i < chars_.size();) {
            CharSlot &slot = chars_[i];
            if (slot.texture == nullptr) {
                ++i;
                continue;
            }
            std::uint8_t alpha = 255;
            if (textbox_prefs_.screen_effects && slot.fade_start != -1.f) {
                if (slot.fade_start < 0.f)
                    slot.fade_start = elapsed;
                const float ct = (elapsed - slot.fade_start) / std::max(0.06f, char_fade_dur);
                if (ct < 1.f)
                    alpha = static_cast<std::uint8_t>(std::max(0.f, ct) * 255.f);
            }
            if (slot.move_start != -1.f) {
                if (slot.move_start < 0.f)
                    slot.move_start = elapsed;
                const float mt = (elapsed - slot.move_start) / std::max(0.05f, slot.move_dur);
                if (mt >= 1.0f) {
                    slot.x = slot.move_to_x;
                    slot.y = slot.move_to_y;
                    slot.move_start = -1.f;
                    if (slot.leaving) {
                        SDL_DestroyTexture(slot.texture);
                        chars_.erase(chars_.begin() + static_cast<std::ptrdiff_t>(i));
                        continue;
                    }
                } else {
                    const float e = std::max(0.f, mt);
                    slot.x = slot.move_from_x + static_cast<int>((slot.move_to_x - slot.move_from_x) * e);
                    slot.y = slot.move_from_y + static_cast<int>((slot.move_to_y - slot.move_from_y) * e);
                    if (slot.leaving)
                        alpha = static_cast<std::uint8_t>((1.f - e) * 255.f);
                }
            }
            SDL_SetTextureAlphaMod(slot.texture, alpha);
            int cx = kScreenW / 2;
            const int scale_half = (aspect_mode == 0) ? 105 : 145;
            if (active_count >= 2 && all_centered) {
                // Auto-distribute simultaneous sprites cleanly side-by-side instead of overlapping!
                if (active_count == 2) {
                    const int off = (aspect_mode == 0) ? 72 : 92;
                    cx = (visible_idx == 0) ? (kScreenW / 2 - off) : (kScreenW / 2 + off);
                } else {
                    const int span = (aspect_mode == 0) ? 216 : 296;
                    cx = (kScreenW - span) / 2 + (span * visible_idx) / std::max(1, active_count - 1);
                }
            } else if (active_count == 2 && std::abs(slot.x) <= 20) {
                // When one character stays at x=0 while the other shifts sideways, nudge the centered
                // character slightly opposite so both stay clearly visible side-by-side inside 4:3.
                int other_x = 0;
                for (const CharSlot &o : chars_) {
                    if (o.texture != nullptr && &o != &slot) {
                        other_x = o.x;
                        break;
                    }
                }
                if (std::abs(other_x) >= 120) {
                    const int nudge = (aspect_mode == 0) ? 58 : 64;
                    cx = kScreenW / 2 + ((other_x > 0) ? -nudge : nudge);
                } else {
                    const int clamped_x = std::max(-320, std::min(320, slot.x));
                    cx = kScreenW / 2 + (clamped_x * scale_half) / 320;
                }
            } else {
                // Softly scale & clamp PC 800px offsets so extreme values (e.g. x=400) never clip off-screen.
                const int clamped_x = std::max(-320, std::min(320, slot.x));
                cx = kScreenW / 2 + (clamped_x * scale_half) / 320;
            }
            // Extra safety guard for wide sprites near the left/right edges when 2+ characters share the
            // stage (respecting active 4:3 pillarbox bounds).
            if (active_count >= 2) {
                const int pad = (aspect_mode == 0) ? 74 : 96;
                cx = std::max(stage_x + pad, std::min(stage_x + stage_w - pad, cx));
            }
            cx += cam_dx / 2;
            const int dst_y = kScreenH - slot.h + slot.bottom_pad + slot.y * kScreenH / 600 + cam_dy / 2;
            SDL_Rect dst{cx - slot.w / 2, dst_y, slot.w, slot.h};
            SDL_RenderCopy(renderer_, slot.texture, nullptr, &dst);
            ++visible_idx;
            ++i;
        }
    }

    // Subtle @Tone atmosphere veil
    if (tone_type_ == "monochrome") {
        fill(renderer_, stage_x, 0, stage_w, kScreenH, 40, 44, 52, 86);
    } else if (tone_type_ == "negative" || tone_type_ == "mono_negative") {
        fill(renderer_, stage_x, 0, stage_w, kScreenH, 22, 18, 56, 108);
    }

    // Zero-VRAM PSP-safe wipe/iris transitions (driven by OP_UPDATE rules & OP_TRANSITION)
    if (trans_active_) {
        if (!textbox_prefs_.screen_effects || skip_mode_) {
            trans_active_ = false;
            trans_start_ = -1.f;
        } else {
            if (trans_start_ < 0.f)
                trans_start_ = elapsed;
            const float tt = (elapsed - trans_start_) / std::max(0.12f, trans_dur_);
            if (tt >= 1.0f) {
                trans_active_ = false;
                trans_start_ = -1.f;
            } else {
                const float p = std::max(0.f, std::min(1.f, tt));
                const float inv = 1.0f - p;
                constexpr int kSteps = 8;
                if (trans_kind_ == "slide_l" || trans_kind_ == "slide_r") {
                    const int cover = static_cast<int>(inv * static_cast<float>(stage_w));
                    const int feath = std::min(32, cover);
                    const int solid = std::max(0, cover - feath);
                    if (trans_kind_ == "slide_l") {
                        if (solid > 0)
                            fill(renderer_, stage_x, 0, solid, kScreenH, 0, 0, 0, 235);
                        if (feath > 0) {
                            const int bw = std::max(1, (feath + kSteps - 1) / kSteps);
                            for (int k = 0; k < kSteps; ++k) {
                                const int x0 = stage_x + solid + k * bw;
                                const int w0 = std::min(bw, stage_x + cover - x0);
                                if (w0 <= 0)
                                    break;
                                const std::uint8_t a =
                                    static_cast<std::uint8_t>(235.f * (1.f - static_cast<float>(k + 1) / (kSteps + 1)));
                                fill(renderer_, x0, 0, w0, kScreenH, 0, 0, 0, a);
                            }
                        }
                    } else {
                        const int right = stage_x + stage_w;
                        if (solid > 0)
                            fill(renderer_, right - solid, 0, solid, kScreenH, 0, 0, 0, 235);
                        if (feath > 0) {
                            const int bw = std::max(1, (feath + kSteps - 1) / kSteps);
                            for (int k = 0; k < kSteps; ++k) {
                                const int x0 = right - solid - (k + 1) * bw;
                                const int x_clamped = std::max(right - cover, x0);
                                const int w0 = (x0 + bw) - x_clamped;
                                if (w0 <= 0)
                                    break;
                                const std::uint8_t a =
                                    static_cast<std::uint8_t>(235.f * (1.f - static_cast<float>(k + 1) / (kSteps + 1)));
                                fill(renderer_, x_clamped, 0, w0, kScreenH, 0, 0, 0, a);
                            }
                        }
                    }
                } else if (trans_kind_ == "slide_u" || trans_kind_ == "slide_d") {
                    const int cover = static_cast<int>(inv * static_cast<float>(kScreenH));
                    const int feath = std::min(28, cover);
                    const int solid = std::max(0, cover - feath);
                    if (trans_kind_ == "slide_u") {
                        if (solid > 0)
                            fill(renderer_, stage_x, 0, stage_w, solid, 0, 0, 0, 235);
                        if (feath > 0) {
                            const int bh = std::max(1, (feath + kSteps - 1) / kSteps);
                            for (int k = 0; k < kSteps; ++k) {
                                const int y0 = solid + k * bh;
                                const int h0 = std::min(bh, cover - y0);
                                if (h0 <= 0)
                                    break;
                                const std::uint8_t a =
                                    static_cast<std::uint8_t>(235.f * (1.f - static_cast<float>(k + 1) / (kSteps + 1)));
                                fill(renderer_, stage_x, y0, stage_w, h0, 0, 0, 0, a);
                            }
                        }
                    } else {
                        if (solid > 0)
                            fill(renderer_, stage_x, kScreenH - solid, stage_w, solid, 0, 0, 0, 235);
                        if (feath > 0) {
                            const int bh = std::max(1, (feath + kSteps - 1) / kSteps);
                            for (int k = 0; k < kSteps; ++k) {
                                const int y0 = kScreenH - solid - (k + 1) * bh;
                                const int y_clamped = std::max(kScreenH - cover, y0);
                                const int h0 = (y0 + bh) - y_clamped;
                                if (h0 <= 0)
                                    break;
                                const std::uint8_t a =
                                    static_cast<std::uint8_t>(235.f * (1.f - static_cast<float>(k + 1) / (kSteps + 1)));
                                fill(renderer_, stage_x, y_clamped, stage_w, h0, 0, 0, 0, a);
                            }
                        }
                    }
                } else if (trans_kind_ == "circle") {
                    const int ox = static_cast<int>(inv * static_cast<float>(stage_w / 2));
                    const int oy = static_cast<int>(inv * static_cast<float>(kScreenH / 2));
                    const std::uint8_t a = static_cast<std::uint8_t>(std::min(235.f, inv * 260.f));
                    if (oy > 0) {
                        fill(renderer_, stage_x, 0, stage_w, oy, 0, 0, 0, a);
                        fill(renderer_, stage_x, kScreenH - oy, stage_w, oy, 0, 0, 0, a);
                    }
                    if (ox > 0) {
                        fill(renderer_, stage_x, oy, ox, std::max(0, kScreenH - oy * 2), 0, 0, 0, a);
                        fill(renderer_, stage_x + stage_w - ox, oy, ox, std::max(0, kScreenH - oy * 2), 0, 0, 0, a);
                    }
                } else {
                    // Mosaic / noise: 8 staggered horizontal slats (zero VRAM, 8 draw calls)
                    constexpr int kSlats = 8;
                    const int slat_h = (kScreenH + kSlats - 1) / kSlats;
                    for (int s = 0; s < kSlats; ++s) {
                        const float sp = std::max(0.f, std::min(1.f, inv * 1.35f - static_cast<float>(s % 3) * 0.12f));
                        const int h = static_cast<int>(sp * static_cast<float>(slat_h));
                        if (h > 0)
                            fill(renderer_, stage_x, s * slat_h, stage_w, h, 0, 0, 0, 225);
                    }
                }
            }
        }
    }
    SDL_RenderSetClipRect(renderer_, nullptr);

    if (flash_active_) {
        if (flash_start_ < 0.f)
            flash_start_ = elapsed;
        const float ft = (elapsed - flash_start_) / std::max(0.05f, flash_dur_);
        if (ft >= 1.0f)
            flash_active_ = false;
        else {
            const std::uint8_t fa = static_cast<std::uint8_t>((1.0f - std::max(0.f, ft)) * 220.f);
            fill(renderer_, 0, 0, kScreenW, kScreenH, flash_color_.r, flash_color_.g, flash_color_.b, fa);
        }
    }

    if (backlog_open_) {
        render_backlog();
        return;
    }

    if (choosing_) {
        render_choices(elapsed);
        return;
    }

    // Fast-forward Skip Mode stepping (frozen when paused)
    if (!paused && skip_mode_ && waiting_ && !choosing_ && !backlog_open_) {
        if (elapsed - last_skip_step_ >= 0.06f) {
            last_skip_step_ = elapsed;
            waiting_ = false;
            run_until_pause();
        }
    }

    if (ui_hidden_)
        return;

    // Typewriter reveal (optionally synced to live voice line duration) & Auto Mode progression
    std::size_t vis_chars = line_.size();
    float cps = text_speed_cps(textbox_prefs_.text_speed);
    if (textbox_prefs_.voice_sync && last_voice_dur_sec_ > 0.25f && !line_.empty() && cps > 0.f &&
        !skip_mode_) {
        cps = std::max(14.f, static_cast<float>(line_.size()) / (last_voice_dur_sec_ * 0.90f));
    }
    const bool in_transition = bg_fade_active_ || trans_active_;
    if (!paused && !in_transition && waiting_ && !line_fully_shown_ && cps > 0.f) {
        if (line_start_elapsed_ < 0.f)
            line_start_elapsed_ = elapsed;
        const float dt = std::max(0.f, elapsed - line_start_elapsed_);
        const std::size_t calc = std::max<std::size_t>(1u, static_cast<std::size_t>(dt * cps));
        if (calc >= line_.size()) {
            line_fully_shown_ = true;
            line_done_elapsed_ = elapsed;
        } else {
            vis_chars = calc;
        }
    } else if (!paused && !in_transition && waiting_ && line_fully_shown_ && line_done_elapsed_ < 0.f) {
        line_done_elapsed_ = elapsed;
    }

    // Auto Mode: always works when toggled with START (even if Settings auto_speed is 0/default -> 2.6s),
    // and waits for active voice lines to finish before starting the reading pause!
    const float raw_auto = auto_mode_delay_sec(textbox_prefs_.auto_speed);
    const float auto_delay = auto_mode_ ? (raw_auto > 0.f ? raw_auto : 2.6f) : raw_auto;
    if (!paused && !in_transition && auto_mode_ && auto_delay > 0.f && waiting_ && line_fully_shown_ && !choosing_ &&
        !backlog_open_) {
        if (textbox_prefs_.auto_wait_voice && is_voice_playing()) {
            // Keep resetting the post-voice pause clock until the voice line finishes speaking.
            line_done_elapsed_ = elapsed;
        } else if (elapsed - line_done_elapsed_ >= auto_delay) {
            waiting_ = false;
            run_until_pause();
            // Prevent 1-frame flash of the new line using the previous line's vis_chars.
            vis_chars = line_fully_shown_ ? line_.size() : 0u;
            if (++lines_since_autosave_ >= 25) {
                lines_since_autosave_ = 0;
                save_progress();
            }
        }
    }

    const UiTheme &theme = (active_theme_ != nullptr)
                               ? *active_theme_
                               : get_theme(light_theme_ ? ThemeId::SoraSky8Bit : ThemeId::NightRabbit);
    if (!bg_fade_active_ && !trans_active_) {
        draw_styled_textbox(renderer_, theme, textbox_prefs_, speaker_, line_, elapsed,
                            waiting_ && line_fully_shown_, ended_, vis_chars);
        render_quick_bar(theme);
    }

    // Top-right translucent status pill (scenario + Auto/Skip + Log)
    SoftText &st = soft_text();
    if (textbox_prefs_.show_status_pill) {
        const TextBoxPalette pal = resolve_textbox_palette(theme, textbox_prefs_);
        const Rgba pill_bg = pal.dark_bg ? Rgba{18, 20, 44, 188} : Rgba{252, 253, 255, 206};
        const Rgba pill_out = pal.dark_bg ? Rgba{170, 168, 224, 145} : Rgba{120, 158, 224, 180};
        const Rgba muted_c = pal.dark_bg ? Rgba{188, 186, 220, 255} : Rgba{94, 110, 148, 255};
        const bool show_auto = (auto_mode_ && auto_delay > 0.f);
        const int pw = (show_auto || skip_mode_) ? 166 : 124;
        ui_fill_round_rect(renderer_, kScreenW - pw - 10, 6, pw, 18, 9, pill_bg);
        ui_stroke_round_rect(renderer_, kScreenW - pw - 10, 6, pw, 18, 9, pill_out);
        std::string pill_sc = current_scenario_;
        if (pill_sc.size() > 10u)
            pill_sc = pill_sc.substr(0, 9u) + "..";
        st.draw(kScreenW - pw, 9, pill_sc, muted_c, 10, FontKind::Body);
        if (skip_mode_)
            st.draw(kScreenW - 88, 9, "Skip", pal.accent, 10, FontKind::Body);
        else if (show_auto)
            st.draw(kScreenW - 88, 9, "Auto", pal.accent, 10, FontKind::Body);
        st.draw(kScreenW - 50, 9, "Log", pal.accent, 10, FontKind::Body);
    }

    // Soft floating toast notification (Q.Save / Q.Load / Rollback / Skip stop)
    if (!toast_msg_.empty() && elapsed < toast_until_) {
        const int tw = std::max(108, st.measure_width(toast_msg_, 10, FontKind::Body) + 26);
        ui_fill_round_rect(renderer_, 14, 8, tw, 20, 10, {36, 136, 102, 228});
        st.draw_center(14 + tw / 2, 11, toast_msg_, {255, 255, 255, 255}, 10, FontKind::Body);
    }
}

} // namespace lr
