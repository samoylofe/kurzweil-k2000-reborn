#pragma once
// The front panel, 1200 x 622 and scaled to the window: the rack panel (resources/skin), and the keyboard under it.
#include <functional>
#include <vector>

#include "Processor.h"
#include "Settings.h"

struct PanelItem {
    const char* id;  // a name of src/k2/buttons.h, a parameter, "settings", or a drive
    float x, y, w, h;
    juce::Rectangle<float> area() const { return {x, y, w, h}; }
};

class Panel : public juce::AudioProcessorEditor, public juce::FileDragAndDropTarget, private juce::Timer {
public:
    static constexpr float kWidth = 1200, kHeight = 622, kRack = 400;
    explicit Panel(K2Processor&);
    ~Panel() override;

    static const std::vector<PanelItem>& items();
    static juce::Rectangle<float> display() { return {230.3f, 83.4f, 360, 96}; }
    static juce::Rectangle<float> keys() { return {346, 412, 830, 190}; }
    static juce::Rectangle<float> wheel() { return {795.5f, 76, 120, 120}; }
    std::function<void(const k2::app::PanelEvent&)> post;  // to the engine; the checks listen here
    SettingsPage& settingsPage() { return settings_; }
    void timerCallback() override;

    void paint(juce::Graphics&) override;
    void resized() override;
    void mouseDown(const juce::MouseEvent&) override;
    void mouseDrag(const juce::MouseEvent&) override;
    void mouseUp(const juce::MouseEvent&) override;
    void mouseWheelMove(const juce::MouseEvent&, const juce::MouseWheelDetails&) override;
    bool isInterestedInFileDrag(const juce::StringArray&) override { return true; }
    void filesDropped(const juce::StringArray&, int x, int y) override;

private:
    bool cut() const { return hidden_ && !settings_.isVisible(); }  // no keyboard; the settings page needs the whole height
    float height() const { return cut() ? kRack : kHeight; }
    void fit(int width);  // the window's shape to that
    juce::Point<float> at(const juce::MouseEvent& e) const { return e.position / (float(getWidth()) / kWidth); }
    juce::Rectangle<float> onScreen(juce::Rectangle<float> r) const { return r * (float(getWidth()) / kWidth); }
    int wheelFrame() const;  // of the wheel's strip, where it stands now
    juce::Rectangle<float> handle(const PanelItem&) const;  // where the slider or wheel is now
    void drawDown(juce::Graphics&, const char* art, juce::Rectangle<float>) const;  // a pressed part of the keyboard
    juce::RangedAudioParameter* parameter(const juce::String& id) const { return processor_.params().getParameter(id); }
    void redraw(juce::Rectangle<float>);
    void playKey(juce::Point<float>);  // the key under the mouse, if there is one
    void release();
    void diskMenu(const PanelItem&, k2::Drive);
    void choose(const juce::String& title, const juce::String& pattern, int flags, std::function<bool(const juce::Array<juce::File>&, juce::String&)>);
    void tell(const juce::String& text);

    K2Processor& processor_;
    juce::SharedResourcePointer<Lettering> letters_;
    SettingsPage settings_;
    k2::app::Picture picture_;
    juce::Image image_;
    bool dark_ = false;  // the display: light on blue
    bool indigo_ = false;  // the case, as the K2VX's
    bool hidden_ = false;  // the keyboard, with the sliders, wheels and pedals
    juce::String message_;
    bool on_ = false;  // there is an engine
    juce::String os_;
    std::array<juce::String, 3> disks_;  // as the slots show them
    std::unique_ptr<juce::FileChooser> chooser_;
    std::array<float, 9> shown_{};  // of the parameters

    // What the mouse holds:
    std::vector<int> pressed_;  // codes of the buttons drawn as pressed
    int code_ = -1;             // the button's code, or the pair's
    int key_ = -1;
    juce::RangedAudioParameter* held_ = nullptr;
    float from_ = 0, fromY_ = 0;  // of a key too: what the pressure was, and where it was struck
    bool turning_ = false;
    float angle_ = 0, turned_ = 0, dial_ = -.72f;  // the wheel: of the mouse, not yet sent, as drawn
};
