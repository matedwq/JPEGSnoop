// JPEGsnoop - JPEG Image Decoder & Analysis Utility
// Original dialogs Copyright (C) 2017 Calvin Hass.
// Native port preserves their resource templates, field-transfer order and
// cancellation behavior. GPL-2.0-or-later; see LICENSE.txt.
#include "Dialogs.h"
#include "DialogRuntime.h"
#include "../resource.h"
#include "../AboutLicense.h"
#include <array>
#include <cstring>
#include <string_view>

namespace jpeg_ui {
namespace {

std::wstring about_license()
{
    const unsigned char* input = kAboutLicensePacked;
    const auto* const end = input + sizeof(kAboutLicensePacked);
    std::array<unsigned char, kAboutLicenseBytes> plain{};
    unsigned used = 0;
    const auto length = [&](unsigned initial, unsigned& value) {
        value = initial;
        if (initial == 15) {
            unsigned part;
            do {
                if (input == end) return false;
                part = *input++;
                if (value > kAboutLicenseBytes - part) return false;
                value += part;
            } while (part == 255);
        }
        return true;
    };
    const auto decode = [&] {
        while (input != end) {
            const unsigned token = *input++;
            unsigned count;
            if (!length(token >> 4, count) || count > kAboutLicenseBytes - used ||
                count > static_cast<unsigned>(end - input)) return false;
            std::memcpy(plain.data() + used, input, count);
            input += count;
            used += count;
            if (input == end) break;
            if (end - input < 2) return false;
            const unsigned offset = input[0] | (static_cast<unsigned>(input[1]) << 8);
            input += 2;
            if (!offset || offset > used || !length(token & 15, count) ||
                kAboutLicenseBytes - used < 4 || count > kAboutLicenseBytes - used - 4) return false;
            count += 4;
            while (count--) {
                plain[used] = plain[used - offset];
                ++used;
            }
        }
        return used == kAboutLicenseBytes;
    };
    if (!decode()) return L"License text unavailable. See LICENSE.txt.";
    std::wstring result;
    result.reserve(plain.size());
    for (const auto ch : plain) {
        if (ch == '\n') result.push_back(L'\r');
        result.push_back(static_cast<wchar_t>(ch));
    }
    return result;
}

class AboutSession final : public detail::Session {
public:
    AboutSession(const DialogContext& context, const AboutModel& model) noexcept : Session(context), model_(model) {}
private:
    const AboutModel& model_;
    bool initialize() override {
        detail::set_text(window_, IDC_VER_NUM, L"Version " + model_.version + L" (" + architecture_name() + L")");
        detail::set_text(window_, IDC_ABOUT_LICENSE, about_license());
        const auto edit = detail::control(window_, IDC_ABOUT_LICENSE);
        SendMessageW(edit, EM_SETSEL, 0, 0);
        const auto first = SendMessageW(edit, EM_GETFIRSTVISIBLELINE, 0, 0);
        SendMessageW(edit, EM_LINESCROLL, 0, -first);
        SetFocus(detail::control(window_, IDOK));
        return false;
    }
};

class ExportJpegSession final : public detail::Session {
public:
    ExportJpegSession(const DialogContext& context, ExportJpegModel& model) noexcept : Session(context), model_(model) {}
private:
    ExportJpegModel& model_;
    bool initialize() override {
        detail::set_check(window_, IDC_OVERLAY, model_.overlays);
        detail::set_check(window_, IDC_DHTAVI, model_.insert_dht);
        detail::set_text(window_, IDC_OFFSET_START, model_.offset_start);
        detail::set_check(window_, IDC_FORCE_EOI, model_.force_eoi);
        detail::set_check(window_, IDC_IGNORE_EOI, model_.ignore_eoi);
        detail::set_check(window_, IDC_FORCE_SOI, model_.force_soi);
        detail::set_check(window_, IDC_EXT_ALL, model_.extract_all);
        return true;
    }
    bool accept() override {
        model_.overlays = detail::get_check(window_, IDC_OVERLAY);
        model_.insert_dht = detail::get_check(window_, IDC_DHTAVI);
        model_.offset_start = detail::get_text(window_, IDC_OFFSET_START);
        model_.force_eoi = detail::get_check(window_, IDC_FORCE_EOI);
        model_.ignore_eoi = detail::get_check(window_, IDC_IGNORE_EOI);
        model_.force_soi = detail::get_check(window_, IDC_FORCE_SOI);
        model_.extract_all = detail::get_check(window_, IDC_EXT_ALL);
        return true;
    }
};

class ExportTiffSession final : public detail::Session {
public:
    ExportTiffSession(const DialogContext& context, ExportTiffModel& model) noexcept : Session(context), model_(model) {}
private:
    ExportTiffModel& model_;
    static constexpr std::array<int, 3> radios{IDC_RAD_RGB8, IDC_RAD_RGB16, IDC_RAD_YCC8};
    bool initialize() override {
        // The original OnInitDialog resets the object field, not only the UI.
        model_.format = TiffFormat::rgb8;
        for (std::size_t i = 0; i < radios.size(); ++i)
            detail::set_check(window_, radios[i], i == 0);
        detail::set_text(window_, IDC_EDIT_FNAME, model_.filename);
        return true;
    }
    bool accept() override {
        model_.format = TiffFormat::none;
        for (std::size_t i = 0; i < radios.size(); ++i) {
            if (detail::get_check(window_, radios[i])) {
                model_.format = static_cast<TiffFormat>(i);
                break;
            }
        }
        model_.filename = detail::get_text(window_, IDC_EDIT_FNAME);
        return true;
    }
};

class VideoRangeSession final : public detail::Session {
public:
    VideoRangeSession(const DialogContext& context, VideoRangeModel& model) noexcept : Session(context), model_(model) {}
private:
    VideoRangeModel& model_;
    bool initialize() override {
        detail::set_unsigned(window_, IDC_VIDEO_MIN_VALUE, model_.minimum_value);
        detail::set_unsigned(window_, IDC_VIDEO_MAX_VALUE, model_.maximum_value);
        const auto minimum = detail::control(window_, IDC_VIDEO_MIN_UNIT);
        const auto maximum = detail::control(window_, IDC_VIDEO_MAX_UNIT);
        for (const auto label : {L"Bytes (B)", L"KiB", L"MiB", L"GiB"}) {
            SendMessageW(minimum, CB_ADDSTRING, 0, reinterpret_cast<LPARAM>(label));
            SendMessageW(maximum, CB_ADDSTRING, 0, reinterpret_cast<LPARAM>(label));
        }
        SendMessageW(minimum, CB_SETCURSEL, static_cast<WPARAM>(model_.minimum_unit), 0);
        SendMessageW(maximum, CB_SETCURSEL, static_cast<WPARAM>(model_.maximum_unit), 0);
        return true;
    }
    bool accept() override {
        // Keep the old sequential DDX side effects even when validation fails.
        if (!detail::get_unsigned(window_, IDC_VIDEO_MIN_VALUE, model_.minimum_value, context_.application_caption) ||
            !detail::get_unsigned(window_, IDC_VIDEO_MAX_VALUE, model_.maximum_value, context_.application_caption)) return false;
        model_.minimum_unit = static_cast<int>(SendMessageW(detail::control(window_, IDC_VIDEO_MIN_UNIT), CB_GETCURSEL, 0, 0));
        model_.maximum_unit = static_cast<int>(SendMessageW(detail::control(window_, IDC_VIDEO_MAX_UNIT), CB_GETCURSEL, 0, 0));
        if (static_cast<unsigned>(model_.minimum_unit) > 3 || static_cast<unsigned>(model_.maximum_unit) > 3) {
            message(L"Select valid video size units.");
            return false;
        }
        const auto minimum = static_cast<std::uint64_t>(model_.minimum_value) << (10 * model_.minimum_unit);
        const auto maximum = static_cast<std::uint64_t>(model_.maximum_value) << (10 * model_.maximum_unit);
        if (maximum && minimum > maximum) {
            message(L"The video minimum cannot exceed the video maximum.");
            return false;
        }
        return true;
    }
};

} // namespace

const wchar_t* architecture_name() noexcept
{
#if defined(_M_ARM64)
    return L"ARM64";
#elif defined(_M_X64)
    return L"AMD64";
#else
    return L"x86";
#endif
}

ModalResult show_about(const DialogContext& context, const AboutModel& model) noexcept
{
    AboutSession session(context, model);
    return session.run(IDD_ABOUTBOX);
}
ModalResult show_export_jpeg(const DialogContext& context, ExportJpegModel& model) noexcept
{
    ExportJpegSession session(context, model);
    return session.run(IDD_EXPORTDLG);
}
ModalResult show_export_tiff(const DialogContext& context, ExportTiffModel& model) noexcept
{
    ExportTiffSession session(context, model);
    return session.run(IDD_EXPORTTIFFDLG);
}
ModalResult show_video_range(const DialogContext& context, VideoRangeModel& model) noexcept
{
    VideoRangeSession session(context, model);
    return session.run(IDD_VIDEO_RANGE);
}

} // namespace jpeg_ui
