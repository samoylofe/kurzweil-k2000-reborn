#include "Panel.h"

#include <cmath>

#include "Skin.h"
#include "k2/buttons.h"

namespace {

using juce::Colour;
using juce::Rectangle;

// The rack panel is the art of resources/skin, drawn at half its size: design/interface.blend, baked by tools/bake_skin.py,
// which prints these places. The keyboard strip under it is modelled and baked by the same script.
constexpr PanelItem kItems[] = {
    {"edit", 156.9f, 237.8f, 36, 20}, {"soft1", 234.8f, 237.8f, 36, 20}, {"soft2", 295.7f, 237.8f, 36, 20},
    {"soft3", 357.2f, 237.8f, 36, 20}, {"soft4", 419.3f, 237.8f, 36, 20}, {"soft5", 481.4f, 237.8f, 36, 20},
    {"soft6", 542.9f, 237.8f, 36, 20}, {"exit", 621.4f, 237.8f, 36, 20},
    {"program", 173.8f, 281.3f, 35, 20}, {"setup", 236.5f, 281.3f, 35, 20}, {"quickaccess", 298, 281.3f, 35, 20},
    {"effects", 359.5f, 281.3f, 35, 20}, {"midi", 421, 281.3f, 35, 20}, {"master", 482.5f, 281.3f, 35, 20},
    {"song", 544, 281.3f, 35, 20}, {"disk", 606.1f, 281.3f, 35, 20},
    {"chan+", 109.5f, 87.7f, 35, 22.6f}, {"chan-", 109.5f, 131.1f, 35, 22.6f},
    {"up", 698.6f, 87.7f, 35, 24.3f}, {"left", 656.5f, 127.8f, 35, 24.3f}, {"right", 740.6f, 128.2f, 35, 24.3f},
    {"down", 698.4f, 168.1f, 35, 24.3f}, {"minus", 807.1f, 211.2f, 30.7f, 17.5f}, {"plus", 874.5f, 212.4f, 28.2f, 16.1f},
    {"1", 943.8f, 93.6f, 33.5f, 16.8f}, {"2", 988.5f, 93.6f, 33.5f, 16.8f}, {"3", 1035.7f, 93.6f, 33.5f, 16.8f},
    {"4", 943.8f, 131.7f, 33.5f, 16.8f}, {"5", 988.5f, 131.7f, 33.5f, 16.8f}, {"6", 1035.7f, 131.7f, 33.5f, 16.8f},
    {"7", 943.8f, 172.2f, 33.5f, 16.8f}, {"8", 988.5f, 172.2f, 33.5f, 16.8f}, {"9", 1035.7f, 172.2f, 33.5f, 16.8f},
    {"plusminus", 941.9f, 211.4f, 33.5f, 16.8f}, {"0", 986.6f, 211.4f, 33.5f, 16.8f}, {"clear", 1033.8f, 211.4f, 33.5f, 16.8f},
    {"cancel", 940.6f, 250.3f, 48.7f, 17.7f}, {"enter", 1021.8f, 250.3f, 48.7f, 17.7f},
    {"hideKeyboard", 902.1f, 299, 66.8f, 20.3f}, {"settings", 1015.6f, 299, 66.8f, 20.3f}, {"volume", 101, 230.5f, 52, 52},
    {"dataSlider", 66, 572, 32, 20}, {"pitchWheel", 112, 488, 24, 28}, {"modWheel", 150, 558, 24, 28}, {"pressure", 188, 572, 32, 20},
    {"controlPedal", 234, 572, 32, 20}, {"footSwitch1", 282, 444, 44, 22}, {"footSwitch2", 282, 502, 44, 22},
    {"floppy", 708.3f, 245.1f, 180.6f, 22.6f}, {"scsi0", 708.3f, 276.2f, 180.6f, 22.6f}, {"scsi1", 708.3f, 307.2f, 180.6f, 22.6f},
};

// Art pixels to a panel unit.
constexpr int kArt = 2;

constexpr float kSliderTop = 412, kSliderEnd = 592, kTravelTop = 418, kTravelEnd = 586;  // of the sliders, and the wheels
struct Look {
    Colour paper, ink;
};
const Look kLooks[] = {{Colour(0xff7f9ea3), Colour(0xff0b2148)}, {Colour(0xff2f51b4), Colour(0xfff4eedd)}};  // light, dark
// What the code draws of the case's colour: behind the art, and the lettering on it.
struct Skin {
    Colour back, second, letters;
};
const Skin kSkins[] = {
    {Colour(0xff1b1d21), Colour(0xff4db071), Colour(0xfff2eddc)},
    {Colour(0xff191a3c), Colour(0xff62b5a4), Colour(0xffeef0f4)},
};
juce::Image art(const char* name) {
    int size = 0;
    const char* data = SkinData::getNamedResource(name, size);
    jassert(data != nullptr);
    return juce::ImageCache::getFromMemory(data, size);
}
// Where a button's picture is in the art: a little more than its hit area, for the gap round it and its shadow.
Rectangle<int> sprite(const PanelItem& i) {
    const auto r = (i.area() * float(kArt)).toNearestInt();
    return {r.getX() - 6, r.getY() - 6, r.getWidth() + 12, r.getHeight() + 18};
}
// The centres of the mode buttons' lamps, and of the power lamp.
juce::Point<float> lampOf(const PanelItem& i) { return {i.x + 46.3f, i.y + 8.4f}; }  // right of its button
constexpr float kPowerX = 127.5f, kPowerY = 340;
constexpr float kPress = 8, kPressed = 80;  // from where a key was struck, downward: pressure begins, and is full

const k2::ButtonName* button(const char* id) {
    for (const auto& b : k2::kButtons)
        if (!std::strcmp(b.name, id)) return &b;
    return nullptr;
}

const PanelItem* itemAt(juce::Point<float> p) {
    for (const auto& i : kItems)
        if (i.area().expanded(3).contains(p)) return &i;
    return nullptr;
}

bool is(const PanelItem& i, const char* id) { return !std::strcmp(i.id, id); }
int driveOf(const PanelItem& i) { return is(i, "floppy") ? 0 : is(i, "scsi0") ? 1 : is(i, "scsi1") ? 2 : -1; }
bool isWheel(const PanelItem& i) { return is(i, "pitchWheel") || is(i, "modWheel"); }
bool isSwitch(const PanelItem& i) { return is(i, "footSwitch1") || is(i, "footSwitch2"); }
bool isKnob(const PanelItem& i) { return is(i, "volume"); }
constexpr float kKnobTravel = 160;  // dragged this far, from nothing to full
bool isSlider(const PanelItem& i) { return is(i, "dataSlider") || is(i, "pressure") || is(i, "controlPedal"); }

// The whole column that a slider or wheel moves in.
Rectangle<float> column(const PanelItem& i) {
    return isWheel(i) ? Rectangle<float>(i.x, kTravelTop, i.w, kTravelEnd - kTravelTop) : Rectangle<float>(i.x, kSliderTop, i.w, kSliderEnd - kSliderTop);
}

// Keys 36 to 96. White ones first in width, black ones on their edges.
bool isBlack(int key) { return 0x54A >> key % 12 & 1; }
Rectangle<float> keyArea(int key) {
    const auto all = Panel::keys();
    const float width = all.getWidth() / 36;
    int white = 0;
    for (int k = 36; k < key; ++k) white += !isBlack(k);
    const float x = all.getX() + float(white) * width;
    return isBlack(key) ? Rectangle<float>(x - .3f * width, all.getY(), .6f * width, 118) : Rectangle<float>(x, all.getY(), width, all.getHeight());
}

int keyAt(juce::Point<float> p) {
    for (bool black : {true, false})
        for (int k = 36; k <= 96; ++k)
            if (isBlack(k) == black && keyArea(k).contains(p)) return k;
    return -1;
}

}  // namespace

const std::vector<PanelItem>& Panel::items() {
    static const std::vector<PanelItem> all(std::begin(kItems), std::end(kItems));
    return all;
}

Panel::Panel(K2Processor& p) : AudioProcessorEditor(p), processor_(p), settings_(p) {
    post = [this](const k2::app::PanelEvent& e) { processor_.withEngine([&](k2::app::Engine& engine) { engine.post(e); }); };
    setOpaque(true);
    addChildComponent(settings_);
    setResizable(true, true);
    hidden_ = p.settings().getBoolValue("hideKeyboard");
    fit(juce::jlimit(int(kWidth * .6f), int(kWidth * 2), p.settings().getIntValue("panelWidth", int(kWidth))));
    settings_.onVisibility = [this] { fit(getWidth()); };
    startTimerHz(30);
    timerCallback();
}

Panel::~Panel() {
    release();
    auto& s = processor_.settings();
    if (s.getIntValue("panelWidth", int(kWidth)) != getWidth()) {
        processor_.reloadSettings();
        s.setValue("panelWidth", getWidth());
    }
}

void Panel::fit(int width) {
    auto& c = *getConstrainer();
    c.setFixedAspectRatio(double(kWidth) / double(height()));
    c.setSizeLimits(int(kWidth * .6f), int(height() * .6f), int(kWidth * 2), int(height() * 2));
    setSize(width, juce::roundToInt(float(width) * height() / kWidth));
}

void Panel::redraw(Rectangle<float> r) { repaint(onScreen(r).getSmallestIntegerContainer().expanded(2)); }

void Panel::timerCallback() {
    k2::app::Picture p;
    bool fresh = false;
    const bool dark = processor_.settings().getBoolValue("darkDisplay"), turned = dark != dark_;
    dark_ = dark;
    if (turned) redraw(display());
    if (const bool indigo = processor_.settings().getBoolValue("indigo"); indigo != indigo_) {
        indigo_ = indigo;
        repaint();
    }
    const bool on = processor_.withEngine([&](k2::app::Engine& e) { fresh = e.picture(p, turned || !image_.isValid()); });
    if (fresh) {
        if (p.leds != picture_.leds) repaint();
        picture_ = p;
        const Colour paper = kLooks[dark].paper, ink = paper.interpolatedWith(kLooks[dark].ink, juce::jlimit(.1f, 1.f, float(p.contrast) / 64));
        constexpr int n = 7;  // each pixel of the K2000 is n x n here, so that scaling leaves it sharp
        image_ = juce::Image(juce::Image::RGB, 240 * n, 64 * n, false);
        juce::Image::BitmapData bits(image_, juce::Image::BitmapData::writeOnly);
        for (int y = 0; y < 64 * n; ++y)
            for (int x = 0; x < 240 * n; ++x) {
                const int column = x / n;
                bits.setPixelColour(x, y, p.pixels[size_t(y / n * 30 + column / 8)] >> (7 - column % 8) & 1 ? ink : paper);
            }
        redraw(display());
    }
    const auto message = processor_.message();
    const auto os = processor_.os();
    if (on != on_ || message != message_ || os != os_) {
        on_ = on;
        os_ = os;
        message_ = message;
        repaint();
    }
    for (size_t d = 0; d < disks_.size(); ++d)
        if (auto text = processor_.drives().text(k2::Drive(d)); text != disks_[d]) {
            disks_[d] = std::move(text);
            redraw({708, 245, 182, 86});
        }
    const auto& parameters = processor_.getParameters();
    for (int i = 0; i < parameters.size(); ++i)
        if (const float v = parameters[i]->getValue(); v != shown_[size_t(i)]) {
            shown_[size_t(i)] = v;
            repaint();
        }
}

Rectangle<float> Panel::handle(const PanelItem& i) const {
    if (!isWheel(i) && !isSlider(i)) return i.area();
    const auto c = column(i);
    return i.area().withY(c.getY() + (1 - parameter(i.id)->getValue()) * (c.getHeight() - i.h));
}

void Panel::paint(juce::Graphics& g) {
    g.addTransform(juce::AffineTransform::scale(float(getWidth()) / kWidth));
    g.setImageResamplingQuality(juce::Graphics::highResamplingQuality);
    const Skin& skin = kSkins[indigo_];
    const juce::String tag = indigo_ ? "_indigo_png" : "_png";
    g.fillAll(skin.back);
    const auto screen = display().expanded(2.5f, 2);
    if (on_ && image_.isValid()) {
        g.setColour(kLooks[dark_].paper);
        g.fillRect(screen);
        g.drawImage(image_, display());
    } else {
        g.setColour(kLooks[dark_].paper);
        g.fillRect(screen);
        g.setColour(kLooks[dark_].ink);
        g.setFont(letters_->regular(17));
        g.drawFittedText(message_, display().reduced(16).toNearestInt(), juce::Justification::centred, 5);
    }
    const Rectangle<float> rack(0, 0, kWidth, kRack);
    g.drawImage(art(("chassis" + tag).toRawUTF8()), rack);
    if (!cut()) g.drawImage(art(("keyboard" + tag).toRawUTF8()), Rectangle<float>(0, kRack, kWidth, kHeight - kRack));
    g.drawImage(art("glass_png"), screen);

    if (os_.isNotEmpty()) {
        g.setColour(skin.second);
        g.setFont(letters_->regular(14));
        g.drawSingleLineText("OS v" + os_, 516, 48);
    }
    if (on_ && message_.isNotEmpty()) {
        g.setColour(Colour(0xffffc060));
        g.setFont(letters_->regular(14));
        g.drawFittedText(message_, 806, 336, 306, 44, juce::Justification::centred, 2);
    }

    const auto lamp = [&](juce::Point<float> at) { g.drawImage(art("led_png"), Rectangle<float>(40, 40).withCentre(at)); };
    if (on_) lamp({kPowerX, kPowerY});
    const auto frame = [&](const char* name, Rectangle<float> to, int number) {  // of a strip of square frames, one above another
        const auto strip = art(name);
        const int side = strip.getWidth();
        g.drawImage(strip.getClippedImage({0, number * side, side, side}), to);
    };
    frame("wheel_png", wheel(), wheelFrame());
    frame("volume_png", {101, 230.5f, 52, 52}, juce::roundToInt(parameter("volume")->getValue() * 63));

    for (const auto& i : kItems) {
        const auto* b = button(i.id);
        const bool down = b && std::find(pressed_.begin(), pressed_.end(), int(b->code)) != pressed_.end();
        if (b || is(i, "settings") || is(i, "hideKeyboard")) {
            if (down) {
                const auto r = sprite(i);
                g.drawImage(art(("keys_down" + tag).toRawUTF8()).getClippedImage(r), r.toFloat() / float(kArt));
                g.setColour(Colour(0x30ffffff));
                g.fillRoundedRectangle(i.area().translated(0, 1), 4);
            }
            if (b && int(b->code) >> 3 == 8 && on_ && picture_.leds >> (int(b->code) & 7) & 1) lamp(lampOf(i));
            continue;
        }
        if (const int d = driveOf(i); d >= 0) {
            const auto& name = disks_[size_t(d)];
            g.setColour(name.isEmpty() ? Colour(0xff6d737d) : skin.letters);
            g.setFont(letters_->regular(12));
            g.drawText(name.isEmpty() ? "Empty" : name, i.area().reduced(8, 0), juce::Justification::centred);
            continue;
        }
        if (isKnob(i) || cut()) continue;  // the keyboard strip from here
        if (isWheel(i)) {  // 32 pictures of it, from the bottom of its travel to the top
            const auto strip = art(is(i, "pitchWheel") ? "pitch_png" : "mod_png");
            const int number = juce::roundToInt(parameter(i.id)->getValue() * 31), tall = strip.getHeight() / 32;
            g.drawImage(strip.getClippedImage({0, number * tall, strip.getWidth(), tall}), column(i));
        } else if (isSlider(i)) {
            g.drawImage(art("cap_png"), Rectangle<float>(44, 32).withPosition(handle(i).getPosition().translated(-6, -5)));
        } else if (parameter(i.id)->getValue() > .5f) {  // a pedal's switch, down
            drawDown(g, "keyboard_down_png", i.area());
            g.setColour(Colour(0x40ffffff));
            g.fillRoundedRectangle(i.area(), 4);
        }
    }
    if (cut() || key_ < 0) return;
    // The key that is held, from the picture with its kind pressed. A white one is not drawn over the black ones beside it.
    const juce::Graphics::ScopedSaveState state(g);
    const bool black = isBlack(key_);
    if (!black)
        for (int k = 36; k <= 96; ++k)
            if (isBlack(k)) g.excludeClipRegion(keyArea(k).getSmallestIntegerContainer());
    drawDown(g, black ? "keyboard_down_black_png" : "keyboard_down_png", keyArea(key_));
}

// A part of the keyboard's art with things pressed, where the panel has it.
void Panel::drawDown(juce::Graphics& g, const char* name, Rectangle<float> area) const {
    const auto from = ((area.translated(0, -kRack)) * float(kArt)).getSmallestIntegerContainer();
    g.drawImage(art(name).getClippedImage(from), from.toFloat() / float(kArt) + juce::Point<float>(0, kRack));
}

int Panel::wheelFrame() const {  // frame 0 has its dimple at -0.726 rad from the top
    const float turns = (dial_ + .726f) / juce::MathConstants<float>::twoPi;
    return juce::roundToInt((turns - std::floor(turns)) * 64) % 64;
}

void Panel::resized() {
    settings_.setBounds(0, 0, int(kWidth), int(kHeight));
    settings_.setTransform(juce::AffineTransform::scale(float(getWidth()) / kWidth));
}

void Panel::playKey(juce::Point<float> p) {
    const int key = keyAt(p);
    if (key < 0 || key == key_) return;  // past the end of the keyboard the last one stays held
    if (key_ >= 0) post({k2::app::PanelEvent::Key, uint8_t(key_), 0});
    key_ = key;
    const auto r = keyArea(key);
    post({k2::app::PanelEvent::Key, uint8_t(key), int16_t(juce::jlimit(1, 127, 1 + int(127 * (p.y - r.getY()) / r.getHeight())))});
    redraw(keys());
}

void Panel::release() {
    if (code_ >= 0) post({k2::app::PanelEvent::Button, uint8_t(code_), 0});
    if (key_ >= 0) post({k2::app::PanelEvent::Key, uint8_t(key_), 0});
    if (held_) {
        const auto id = held_->paramID;
        if (id == "pressure" && key_ >= 0) held_->setValueNotifyingHost(from_);
        if (id == "pitchWheel") held_->setValueNotifyingHost(.5f);
        if (id.startsWith("footSwitch")) held_->setValueNotifyingHost(0);
        held_->endChangeGesture();
    }
    code_ = key_ = -1;
    held_ = nullptr;
    turning_ = false;
    pressed_.clear();
    repaint();
}

void Panel::mouseDown(const juce::MouseEvent& e) {
    release();  // of a second mouse button
    const auto p = at(e);
    if (cut() && p.y >= kRack) return;
    const bool right = e.mods.isPopupMenu();
    if (wheel().contains(p) && !right) {
        turning_ = true;
        angle_ = wheel().getCentre().getAngleToPoint(p);
        turned_ = 0;
        return;
    }
    if (keys().contains(p) && !right) {
        fromY_ = p.y;
        return playKey(p);
    }
    const PanelItem* hit = itemAt(p);
    for (const auto& i : kItems)
        if ((isSlider(i) || isWheel(i)) && column(i).contains(p)) hit = &i;
    if (!hit) return;
    if (is(*hit, "settings")) {
        settings_.open();
    } else if (is(*hit, "hideKeyboard")) {
        auto& s = processor_.settings();
        processor_.reloadSettings();
        s.setValue("hideKeyboard", hidden_ = !hidden_);
        fit(getWidth());
    } else if (const int d = driveOf(*hit); d >= 0) {
        diskMenu(*hit, k2::Drive(d));
    } else if (const auto* b = button(hit->id)) {
        const int pair = k2::pairCode(b->code);
        if (right && pair < 0) return;
        code_ = right ? pair : int(b->code);
        for (const auto& other : k2::kButtons)
            if (other.code == b->code || (right && k2::pairCode(other.code) == pair)) pressed_.push_back(int(other.code));
        post({k2::app::PanelEvent::Button, uint8_t(code_), 1});
        redraw({0, 50, kWidth, 300});
    } else if (auto* parameterHit = parameter(hit->id)) {
        parameterHit->beginChangeGesture();
        if (isSwitch(*hit) && right) {  // stays as it is
            parameterHit->setValueNotifyingHost(parameterHit->getValue() > .5f ? 0.f : 1.f);
            parameterHit->endChangeGesture();
            return;
        }
        held_ = parameterHit;
        if (isSwitch(*hit)) held_->setValueNotifyingHost(1);
        from_ = held_->getValue();
        fromY_ = p.y;
    }
}

void Panel::mouseDrag(const juce::MouseEvent& e) {
    const auto p = at(e);
    if (key_ >= 0) {
        playKey({p.x, juce::jlimit(keys().getY(), keys().getBottom() - 1, p.y)});
        if (!held_ && p.y > fromY_ + kPress) {
            held_ = parameter("pressure");
            held_->beginChangeGesture();
            from_ = held_->getValue();
        }
        if (held_) held_->setValueNotifyingHost(juce::jlimit(from_, 1.f, from_ + (1 - from_) * (p.y - fromY_ - kPress) / kPressed));
        return;
    }
    if (turning_) {
        const float angle = wheel().getCentre().getAngleToPoint(p), pi = juce::MathConstants<float>::pi;
        const float moved = std::remainder(angle - angle_, 2 * pi);
        angle_ = angle;
        turned_ += moved;
        dial_ += moved;
        constexpr float click = juce::MathConstants<float>::twoPi / 36;  // the real wheel has 36 in a turn
        const int clicks = int(turned_ / click + (turned_ > 0 ? .01f : -.01f));
        turned_ -= float(clicks) * click;
        if (clicks) post({k2::app::PanelEvent::Wheel, 0, int16_t(clicks)});
        return redraw(wheel());
    }
    if (!held_ || held_->paramID.startsWith("footSwitch")) return;
    for (const auto& i : kItems)
        if (held_->paramID == i.id) held_->setValueNotifyingHost(juce::jlimit(0.f, 1.f, from_ + (fromY_ - p.y) / (isKnob(i) ? kKnobTravel : column(i).getHeight() - i.h)));
}

void Panel::mouseUp(const juce::MouseEvent&) { release(); }

void Panel::tell(const juce::String& text) {
    if (text.isNotEmpty()) juce::AlertWindow::showMessageBoxAsync(juce::MessageBoxIconType::InfoIcon, "K2000 Reborn", text, {}, this);
}

void Panel::choose(const juce::String& title, const juce::String& pattern, int mode, std::function<bool(const juce::Array<juce::File>&, juce::String&)> use) {
    auto& s = processor_.settings();
    chooser_ = std::make_unique<juce::FileChooser>(title, juce::File(s.getValue("diskFolder", juce::File::getSpecialLocation(juce::File::userDocumentsDirectory).getFullPathName())), pattern);
    chooser_->launchAsync(mode, [this, use = std::move(use)](const juce::FileChooser& c) {
        const auto files = c.getResults();
        if (files.isEmpty()) return;
        auto& settings = processor_.settings();
        processor_.reloadSettings();
        settings.setValue("diskFolder", files[0].getParentDirectory().getFullPathName());
        juce::String err;
        use(files, err);
        tell(err);
    });
}

void Panel::diskMenu(const PanelItem& item, k2::Drive d) {
    using Browser = juce::FileBrowserComponent;
    using Files = juce::Array<juce::File>;
    auto& drives = processor_.drives();
    const bool floppy = d == k2::Drive::Floppy;
    juce::PopupMenu menu;
    menu.addItem(floppy ? "Open a floppy image..." : "Open a hard disk or CD image...", [this, d, &drives] {
        choose("Open a disk image", "*", Browser::openMode | Browser::canSelectFiles, [d, &drives](const Files& f, juce::String& err) { return drives.insert(d, f[0], err); });
    });
    if (d == k2::Drive::Scsi1)
        menu.addItem("Open K2000 files...", [this, &drives] {
            choose("Open K2000 files", "*.krz;*.k25;*.k26;*.mid;*.wav;*.aif;*.aiff;*.KRZ;*.K25;*.K26;*.MID;*.WAV;*.AIF", Browser::openMode | Browser::canSelectFiles | Browser::canSelectMultipleItems,
                   [&drives](const Files& f, juce::String& err) { return drives.insertFiles(f, err); });
        });
    menu.addItem(floppy ? "New floppy..." : "New hard disk (32 MB)...", [this, d, &drives] {
        choose("Name of the new disk image", "*.img", Browser::saveMode | Browser::canSelectFiles, [d, &drives](const Files& f, juce::String& err) {
            return drives.createEmpty(d, f[0].getFileExtension().isEmpty() ? f[0].withFileExtension("img") : f[0], err);
        });
    });
    menu.addSeparator();
    menu.addItem("Eject", drives.text(d).isNotEmpty() || drives.problem().isNotEmpty(), false, [this, d, &drives] {
        juce::String err;
        if (!drives.eject(d, err)) tell(err);
    });
    const auto area = onScreen(item.area()).getSmallestIntegerContainer();
    menu.showMenuAsync(juce::PopupMenu::Options().withTargetComponent(this).withTargetScreenArea(localAreaToGlobal(area)).withDeletionCheck(*this));
}

// On a drive: into that one. Elsewhere it goes by what it is.
void Panel::filesDropped(const juce::StringArray& names, int x, int y) {
    juce::Array<juce::File> files;
    for (const auto& n : names) files.add(juce::File(n));
    const PanelItem* hit = itemAt(juce::Point<int>(x, y).toFloat() / (float(getWidth()) / kWidth));
    const int d = hit ? driveOf(*hit) : -1;
    auto& drives = processor_.drives();
    juce::String err;
    if (d >= 0 && files.size() == 1 && !files[0].isDirectory() && !Drives::isK2000File(files[0])) drives.insert(k2::Drive(d), files[0], err);
    else drives.drop(files, err);
    tell(err);
}

// Over the wheel or the display: one click a notch, down for the next program, as in any list. A touchpad's small steps are added up.
void Panel::mouseWheelMove(const juce::MouseEvent& e, const juce::MouseWheelDetails& w) {
    const auto p = at(e);
    if (!wheel().contains(p) && !display().contains(p)) return;
    int clicks = w.deltaY > 0 ? -1 : w.deltaY < 0 ? 1 : 0;
    if (w.isSmooth) {
        turned_ -= w.deltaY * 10;
        clicks = int(turned_);
        turned_ -= float(clicks);
    }
    if (!clicks) return;
    post({k2::app::PanelEvent::Wheel, 0, int16_t(clicks)});
    dial_ += float(clicks) * juce::MathConstants<float>::twoPi / 36;
    redraw(wheel());
}
