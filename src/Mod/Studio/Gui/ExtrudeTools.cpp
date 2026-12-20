// SPDX-License-Identifier: LGPL-2.1-or-later
//
// Extrude and Cut, Revolve and Revolve Cut, Inventor's way (engine batches 1 and 2; the layouts are
// studio.viewmodels.feature_layouts, field names of FreeCAD's panels). The user, 2026-12-07: "take some inspiration from Inventor's
// extrude toolbar for how this one should look and work"; the user picked the panel reorganized and a toolbar in
// the 3D view, like Inventor's mini toolbar.
//
// FreeCAD's panel (Part Design's TaskExtrudeParameters) keeps doing the work: Studio's buttons set its own fields,
// as a click there would, and follow them, so its preview, its drag arrow and its OK stay FreeCAD's.
//
// The panel, top to bottom, as Inventor's: Direction (one way, flipped, symmetric, two distances: FreeCAD's sides
// and Reversed), Extents (FreeCAD's Type, named as Inventor names them) and Distance; FreeCAD's other rows (an
// offset, a face to go to, the other way's distance); Output (Join, Cut, Intersect: a Pad, a Pocket, a Pocket's
// Common); More, closed: where it starts, its taper, a direction of its own, "Recompute on change". FreeCAD's
// controls Studio's replace are kept, hidden, and still work. The toolbar, at the bottom of the 3D view left of
// the Tasks panel: the distance, the four directions, the three outputs, OK and Cancel. Picking another output
// calls Python (studio.shell.extrude_direction), which puts the other feature in its place.

#include "ExtrudeTools.h"

#include <algorithm>
#include <climits>

#include <QApplication>
#include <QBoxLayout>
#include <QButtonGroup>
#include <QCheckBox>
#include <QComboBox>
#include <QEvent>
#include <QFrame>
#include <QGridLayout>
#include <QIcon>
#include <QAction>
#include <QGroupBox>
#include <QLabel>
#include <QMdiArea>
#include <QSpinBox>
#include <QPointer>
#include <QSignalBlocker>
#include <QTabWidget>
#include <QTimer>
#include <QToolButton>

#include <Base/Interpreter.h>
#include <Base/Unit.h>
#include <Gui/Control.h>
#include <Gui/MainWindow.h>
#include <Gui/QuantitySpinBox.h>
#include <Gui/SpinBox.h>
#include <Gui/TaskView/TaskView.h>

namespace StudioGui
{
namespace
{
PyObject* outputCallback = nullptr;  // kept for the app's life: no decref without the GIL at exit

enum Direction
{
    OneWay,
    Flipped,
    Symmetric,
    TwoWays
};
constexpr int sidesOne = 0;  // FreeCAD's sidesMode items: One sided, Two sided, Symmetric
constexpr int sidesTwo = 1;
constexpr int sidesSymmetric = 2;

struct Choice
{
    const char* key;
    const char* name;
    const char* text;
    const char* tip;
};
const Choice directions[] = {
    {"one way", "OneWay", "One way", "One way: from the sketch, along its arrow"},
    {"flipped", "Flipped", "Flipped", "Flipped: from the sketch, the other way"},
    {"symmetric", "Symmetric", "Symmetric", "Symmetric: half the distance each way"},
    {"two ways", "TwoWays", "Two distances", "Two distances: one each way"},
};
const Choice outputs[] = {
    {"join", "Join", "Join", "Join: adds to the part"},
    {"cut", "Cut", "Cut", "Cut: takes it out of the part"},
    {"intersect", "Intersect", "Intersect", "Intersect: keeps only what is inside both"},
};

bool takeOut(QLayout* layout, QWidget* widget)  // out of whichever of FreeCAD's nested layouts holds it
{
    if (layout == nullptr) {
        return false;
    }
    for (int i = 0; i < layout->count(); ++i) {
        QLayoutItem* item = layout->itemAt(i);
        if (item->widget() == widget) {
            delete layout->takeAt(i);
            return true;
        }
        if (takeOut(item->layout(), widget)) {
            return true;
        }
    }
    return false;
}

QFrame* separator(QWidget* parent)
{
    auto* line = new QFrame(parent);
    line->setFrameShape(QFrame::VLine);
    line->setFrameShadow(QFrame::Sunken);
    return line;
}

class ExtrudeTools: public QObject
{
public:
    ExtrudeTools(
        QWidget* form,
        const QString& output,
        bool canSwitch,
        const std::map<std::string, QString>& icons,
        const PanelLayout& spec
    )
        : QObject(form)
        , form(form)
        , output(output)
        , canSwitch(canSwitch)
        , icons(icons)
        , spec(spec)
    {
        setObjectName(QStringLiteral("studioExtrudeTools"));
        sides = form->findChild<QComboBox*>(QStringLiteral("sidesMode"));
        reversed = form->findChild<QCheckBox*>(QStringLiteral("checkBoxReversed"));
        length = qobject_cast<Gui::QuantitySpinBox*>(named(spec.size));
        for (const auto& [label, field] : spec.top) {
            if (field == spec.size) {
                labelLength = qobject_cast<QLabel*>(named(label));  // "Distance": "Distance A" with two ways
            }
        }
        layout = qobject_cast<QBoxLayout*>(form->layout());
        // A pattern, a draft: no Direction (FreeCAD's sides and Reversed) or Output; Multi-Transform: no size
        if (!layout || (spec.directions && (!sides || !reversed)) || (!spec.size.isEmpty() && !length)) {
            return;
        }
        buildPanel();
        buildBar();
        if (!spec.directions) {
            placeSoon();
            return;
        }
        connect(sides, qOverload<int>(&QComboBox::currentIndexChanged), this, &ExtrudeTools::followDirection);
        connect(reversed, &QCheckBox::toggled, this, &ExtrudeTools::followDirection);
        if (auto* operation = qobject_cast<QComboBox*>(named("comboOperation"))) {
            // a Cut's operation set elsewhere (Python carrying it over from Intersect): the buttons follow
            connect(operation, qOverload<int>(&QComboBox::currentIndexChanged), this, [this](int index) {
                if (this->output != QStringLiteral("join")) {
                    this->output = index == 1 ? QStringLiteral("intersect") : QStringLiteral("cut");
                    checkOutput();
                }
            });
        }
        followDirection();
        checkOutput();
    }

    ~ExtrudeTools() override
    {
        delete bar.data();  // with the panel (null if its window went first)
    }

protected:
    bool eventFilter(QObject* watched, QEvent* event) override
    {
        const auto type = event->type();
        if (watched == length) {
            if ((type == QEvent::Show || type == QEvent::Hide) && barLength) {
                barLength->setVisible(!length->isHidden());  // the extents decide, as in the panel
                placeSoon();
            }
            return false;
        }
        for (const auto& mirror : mirrors) {
            if (watched == mirror.field) {
                if ((type == QEvent::Show || type == QEvent::Hide) && mirror.field) {
                    for (QWidget* shown : {mirror.box.data(), mirror.label.data()}) {
                        if (shown) {
                            shown->setVisible(!mirror.field->isHidden());  // a pattern's total length or spacing
                        }
                    }
                    placeSoon();
                }
                return false;
            }
        }
        if (watched == form && bar && (type == QEvent::Show || type == QEvent::Hide)) {
            bar->setVisible(type == QEvent::Show);  // closed, a panel can linger until Qt deletes it
            placeSoon();
            return false;
        }
        if (type == QEvent::Resize || type == QEvent::Move || type == QEvent::Show || type == QEvent::Hide) {
            placeSoon();
        }
        return false;
    }

private:
    QString icon(const char* key) const
    {
        auto found = icons.find(key);
        return found != icons.end() ? found->second : QString();
    }

    QToolButton* button(QWidget* parent, const QString& name, const Choice& choice, bool withText)
    {
        auto* b = new QToolButton(parent);
        b->setObjectName(name);
        b->setCheckable(true);
        b->setIcon(QIcon(icon(choice.key)));
        b->setIconSize(QSize(20, 20));
        b->setToolTip(QString::fromUtf8(choice.tip));
        b->setText(QString::fromUtf8(choice.text));
        b->setToolButtonStyle(withText ? Qt::ToolButtonTextBesideIcon : Qt::ToolButtonIconOnly);
        return b;
    }

    QHBoxLayout* choiceRow(
        QWidget* parent,
        QButtonGroup*& group,
        const Choice* choices,
        int count,
        const QString& prefix,
        bool withText
    )
    {
        auto* row = new QHBoxLayout();
        row->setContentsMargins(0, 0, 0, 0);
        row->setSpacing(2);
        group = new QButtonGroup(parent);
        group->setExclusive(true);
        for (int i = 0; i < count; ++i) {
            QToolButton* b = button(parent, prefix + QString::fromUtf8(choices[i].name), choices[i], withText);
            group->addButton(b, i);
            row->addWidget(b);
        }
        return row;
    }

    QWidget* named(const QString& name) const
    {
        if (name.isEmpty()) {
            return nullptr;
        }
        const int slash = name.indexOf(QLatin1Char('/'));  // "part/field": a field inside one part of the panel
        if (slash < 0) {
            return form->findChild<QWidget*>(name);
        }
        QWidget* part = form->findChild<QWidget*>(name.left(slash));
        return part ? part->findChild<QWidget*>(name.mid(slash + 1)) : nullptr;
    }

    QWidget* named(const char* name) const
    {
        return named(QString::fromUtf8(name));
    }

    void moveTo(QGridLayout* grid, int row, int column, const QString& name, int columnSpan = 1)
    {
        if (QWidget* widget = named(name)) {
            // A widget given another parent is hidden until Qt shows it again, on its next round: meanwhile it
            // can't take a value or the focus (FreeCAD's panel and Studio give both straight away). So it is
            // shown at once, unless it was hidden on purpose (FreeCAD hides what the extents don't use).
            const bool hidden = widget->isHidden() && widget->testAttribute(Qt::WA_WState_ExplicitShowHide);
            QWidget* focused = QApplication::focusWidget();  // FreeCAD focuses the distance as the panel opens
            const bool hadFocus = focused && (focused == widget || widget->isAncestorOf(focused));
            takeOut(form->layout(), widget);
            grid->addWidget(widget, row, column, 1, columnSpan);
            widget->setVisible(!hidden);
            if (hadFocus) {
                focused->setFocus(Qt::OtherFocusReason);
                if (auto* box = qobject_cast<Gui::QuantitySpinBox*>(widget)) {
                    box->selectNumber();  // typing replaces it, as before the move
                }
            }
        }
    }

    void rename(const QString& name, const QString& text)
    {
        QWidget* widget = named(name);
        if (auto* label = qobject_cast<QLabel*>(widget)) {
            label->setText(text);
        }
        else if (auto* group = qobject_cast<QGroupBox*>(widget)) {
            group->setTitle(text);
        }
        else if (auto* button = qobject_cast<QAbstractButton*>(widget)) {
            button->setText(text);
        }
    }

    void buildPanel()
    {
        // Direction, then the layout's rows (Extents and Distance; Axis, Extents and Angle), on top
        auto* top = new QWidget(form);
        top->setObjectName(QStringLiteral("studioExtrudeTop"));
        auto* grid = new QGridLayout(top);
        grid->setContentsMargins(0, 0, 0, 0);
        auto* directionLabel = new QLabel(QStringLiteral("Direction"), top);
        int at = 0;
        if (spec.directions) {
            grid->addWidget(directionLabel, 0, 0);
            QHBoxLayout* row = choiceRow(top, panelDirections, directions, 4, QStringLiteral("studioDirection"), false);
            row->addStretch(1);
            grid->addLayout(row, 0, 1);
            at = 1;
        }
        else {
            directionLabel->hide();
        }
        for (const auto& [label, field] : spec.top) {
            moveTo(grid, at, 0, label);
            moveTo(grid, at, 1, field);
            ++at;
        }
        grid->setColumnStretch(1, 1);
        layout->insertWidget(0, top);

        for (const auto& [name, text] : spec.labels) {
            rename(name, text);
        }
        for (const auto& [name, items] : spec.lists) {
            if (auto* combo = qobject_cast<QComboBox*>(named(name))) {
                for (int i = 0; i < combo->count(); ++i) {
                    for (const auto& [freecads, studios] : items) {
                        if (combo->itemText(i) == freecads) {
                            combo->setItemText(i, studios);
                            break;
                        }
                    }
                }
            }
        }

        // What Studio's buttons replace: kept, hidden (FreeCAD shows some of them again: they stay in here)
        auto* hidden = new QWidget(form);
        hidden->setObjectName(QStringLiteral("studioExtrudeReplaced"));
        auto* hiddenRows = new QVBoxLayout(hidden);
        for (const QString& name : spec.replaced) {
            if (QWidget* widget = named(name)) {
                takeOut(form->layout(), widget);
                hiddenRows->addWidget(widget);
            }
        }
        hidden->hide();

        // Buttons for actions FreeCAD keeps in a right-click menu (Multi-Transform's "Add Mirror Transformation"...),
        // under the widget they belong to, two to a row
        addActionButtons();

        // Output, under FreeCAD's rows
        auto* out = new QWidget(form);
        out->setObjectName(QStringLiteral("studioExtrudeOutput"));
        auto* outGrid = new QGridLayout(out);
        outGrid->setContentsMargins(0, 0, 0, 0);
        if (spec.outputs) {
            outGrid->addWidget(new QLabel(QStringLiteral("Output"), out), 0, 0);
            QHBoxLayout* outRow = choiceRow(out, panelOutputs, outputs, 3, QStringLiteral("studioOutput"), true);
            outRow->addStretch(1);
            outGrid->addLayout(outRow, 0, 1);
        }
        outGrid->setColumnStretch(1, 1);
        outGrid->setColumnMinimumWidth(0, directionLabel->sizeHint().width());
        grid->setColumnMinimumWidth(0, directionLabel->sizeHint().width());

        // More, closed
        auto* moreButton = new QToolButton(form);
        moreButton->setObjectName(QStringLiteral("studioExtrudeMoreButton"));
        moreButton->setText(spec.moreText);
        moreButton->setCheckable(true);
        moreButton->setAutoRaise(true);
        moreButton->setArrowType(Qt::RightArrow);
        moreButton->setToolButtonStyle(Qt::ToolButtonTextBesideIcon);
        auto* more = new QWidget(form);
        more->setObjectName(QStringLiteral("studioExtrudeMore"));
        auto* moreGrid = new QGridLayout(more);
        moreGrid->setContentsMargins(0, 0, 0, 0);
        int moreRow = 0;
        for (const auto& rowNames : spec.more) {
            if (rowNames.size() == 1) {
                moveTo(moreGrid, moreRow, 0, rowNames[0], 2);
            }
            else if (rowNames.size() == 2) {
                moveTo(moreGrid, moreRow, 0, rowNames[0]);
                moveTo(moreGrid, moreRow, 1, rowNames[1]);
            }
            ++moreRow;
        }
        moreGrid->setColumnStretch(1, 1);
        more->hide();
        connect(moreButton, &QToolButton::toggled, more, [more, moreButton](bool open) {
            more->setVisible(open);
            moreButton->setArrowType(open ? Qt::DownArrow : Qt::RightArrow);
        });

        layout->addWidget(out);
        layout->addWidget(moreButton);
        layout->addWidget(more);
        layout->addWidget(hidden);
        // Widgets added to a panel already showing wait for Qt's next round to show: shown now, so the distance
        // takes a value or the focus straight away (see moveTo)
        for (QWidget* shown : {top, out, static_cast<QWidget*>(moreButton)}) {
            shown->setVisible(true);
        }
        top->setVisible(at > 0);
        out->setVisible(spec.outputs);
        moreButton->setVisible(!spec.more.empty());

        if (panelDirections) {
            connect(panelDirections, &QButtonGroup::idClicked, this, &ExtrudeTools::pickDirection);
        }
        if (panelOutputs) {
            connect(panelOutputs, &QButtonGroup::idClicked, this, &ExtrudeTools::pickOutput);
        }
    }

    void addActionButtons()
    {
        int column = 0;
        QGridLayout* grid = nullptr;
        QWidget* owner = nullptr;
        for (const auto& names : spec.actions) {
            if (names.size() != 3) {
                continue;
            }
            QWidget* target = named(names[0]);
            if (!target) {
                continue;
            }
            QAction* found = nullptr;
            for (QAction* action : target->actions()) {
                if (action->text() == names[1]) {
                    found = action;
                    break;
                }
            }
            if (!found) {
                continue;
            }
            if (!grid || owner != target) {
                owner = target;
                auto* buttons = new QWidget(target->parentWidget());
                buttons->setObjectName(QStringLiteral("studioActions"));
                grid = new QGridLayout(buttons);
                grid->setContentsMargins(0, 0, 0, 0);
                grid->setSpacing(4);
                column = 0;
                QLayout* holder = target->parentWidget() ? target->parentWidget()->layout() : nullptr;
                auto* box = qobject_cast<QBoxLayout*>(holder);
                const int index = box ? box->indexOf(target) : -1;
                if (box && index >= 0) {
                    box->insertWidget(index + 1, buttons);
                }
                else {
                    layout->addWidget(buttons);
                }
                buttons->setVisible(true);
            }
            auto* b = new QToolButton(grid->parentWidget());
            QString name = names[2];
            name.remove(QLatin1Char(' '));
            b->setObjectName(QStringLiteral("studioAction") + name);
            b->setText(names[2]);
            b->setToolTip(names[1]);
            b->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Fixed);
            QPointer<QAction> action(found);
            connect(b, &QToolButton::clicked, this, [action] {
                QTimer::singleShot(0, [action] {
                    if (action) {
                        action->trigger();
                    }
                });
            });
            grid->addWidget(b, column / 2, column % 2);
            ++column;
        }
    }

    void buildBar()
    {
        Gui::MainWindow* main = Gui::getMainWindow();
        bar = new QFrame(main);
        bar->setObjectName(QStringLiteral("studioExtrudeBar"));
        bar->setFrameShape(QFrame::StyledPanel);
        bar->setAutoFillBackground(true);
        // Two halves: the distance and the directions; the outputs, OK and Cancel. Side by side, or one above the
        // other when that is too wide for the room left of the Tasks panel (place).
        rows = new QBoxLayout(QBoxLayout::LeftToRight, bar);
        rows->setContentsMargins(8, 4, 8, 4);
        rows->setSpacing(4);
        auto* first = new QHBoxLayout();
        first->setSpacing(4);
        auto* second = new QHBoxLayout();
        second->setSpacing(4);

        if (length) {
            barLength = new Gui::QuantitySpinBox(bar);
            barLength->setObjectName(QStringLiteral("studioBarDistance"));
            barLength->setUnit(length->unit());  // a length, or Revolve's angle
            barLength->setRange(length->minimum(), length->maximum());
            barLength->setValue(length->value());
            barLength->setToolTip(spec.oneWay);
            barLength->setMinimumWidth(110);
            barLength->setVisible(!length->isHidden());
            if (!spec.directions) {  // without Direction's buttons beside it, it says what it is
                auto* label = new QLabel(spec.oneWay, bar);
                label->setObjectName(QStringLiteral("studioBarDistanceLabel"));
                label->setVisible(!length->isHidden());
                first->addWidget(label);
                mirrors.push_back({QPointer<QWidget>(length.data()), QPointer<QWidget>(barLength.data()),
                                   QPointer<QWidget>(label)});
            }
            first->addWidget(barLength);
        }
        addBarFields(first);
        if (spec.directions) {
            first->addWidget(separator(bar));
            first->addLayout(choiceRow(bar, barDirections, directions, 4, QStringLiteral("studioBarDirection"), false));
        }
        addBarFlip(first);
        first->addStretch(1);
        middle = separator(bar);
        if (spec.outputs) {
            second->addLayout(choiceRow(bar, barOutputs, outputs, 3, QStringLiteral("studioBarOutput"), false));
            second->addWidget(separator(bar));
        }
        const Choice ok {"finish", "Ok", "OK", "OK: keep it (Enter)"};
        const Choice cancel {"cancel", "Cancel", "Cancel", "Cancel: take it back"};
        QToolButton* okButton = button(bar, QStringLiteral("studioBarOk"), ok, false);
        QToolButton* cancelButton = button(bar, QStringLiteral("studioBarCancel"), cancel, false);
        okButton->setCheckable(false);
        cancelButton->setCheckable(false);
        second->addWidget(okButton);
        second->addWidget(cancelButton);
        second->addStretch(1);
        rows->addLayout(first);
        rows->addWidget(middle);
        rows->addLayout(second);

        if (barDirections) {
            connect(barDirections, &QButtonGroup::idClicked, this, &ExtrudeTools::pickDirection);
        }
        if (barOutputs) {
            connect(barOutputs, &QButtonGroup::idClicked, this, &ExtrudeTools::pickOutput);
        }
        connect(okButton, &QToolButton::clicked, this, [] {
            QTimer::singleShot(0, [] { Gui::Control().accept(); });
        });
        connect(cancelButton, &QToolButton::clicked, this, [] {
            QTimer::singleShot(0, [] { Gui::Control().reject(); });
        });
        if (length) {
            mirrorLength();
        }
        form->installEventFilter(this);  // the bar shows only while its panel does
        main->installEventFilter(this);
        main->getMdiArea()->viewport()->installEventFilter(this);
        if (auto* panel = main->findChild<QTabWidget*>(QStringLiteral("OverlayRight"))) {
            panel->installEventFilter(this);
        }
        place();
        bar->show();
        bar->raise();
    }

    void mirrorLength()
    {
        connect(barLength, &Gui::QuantitySpinBox::returnPressed, this, [] {
            QTimer::singleShot(0, [] { Gui::Control().accept(); });
        });
        // the distance, both ways
        connect(
            barLength,
            qOverload<const Base::Quantity&>(&Gui::QuantitySpinBox::valueChanged),
            this,
            [this](const Base::Quantity& value) {
                if (length && length->value().getValue() != value.getValue()) {
                    length->setValue(value);
                }
            }
        );
        connect(
            length,
            qOverload<const Base::Quantity&>(&Gui::QuantitySpinBox::valueChanged),
            this,
            [this](const Base::Quantity& value) {
                // Not the value it just gave: setting it rewrites its text ("2" as "2.00 in") under the keys
                // still being typed ("2 1/2")
                if (barLength && barLength->value().getValue() != value.getValue()) {
                    const QSignalBlocker quiet(barLength);
                    barLength->setValue(value);
                }
            }
        );

        length->installEventFilter(this);
    }

    // More boxes on the toolbar, each mirroring one of the panel's (a size, or a count), both ways
    void addBarFields(QHBoxLayout* row)
    {
        for (const auto& [name, tip] : spec.bar) {
            QWidget* field = named(name);
            QString objectName = tip;
            objectName.remove(QLatin1Char(' '));
            objectName = QStringLiteral("studioBar") + objectName;
            QWidget* mirror = nullptr;
            if (auto* size = qobject_cast<Gui::QuantitySpinBox*>(field)) {
                auto* box = new Gui::QuantitySpinBox(bar);
                box->setUnit(size->unit());
                box->setRange(size->minimum(), size->maximum());
                box->setValue(size->value());
                box->setMinimumWidth(110);
                QPointer<Gui::QuantitySpinBox> source(size);
                connect(box, qOverload<const Base::Quantity&>(&Gui::QuantitySpinBox::valueChanged), this,
                        [source](const Base::Quantity& value) {
                            if (source && source->value().getValue() != value.getValue()) {
                                source->setValue(value);
                            }
                        });
                connect(size, qOverload<const Base::Quantity&>(&Gui::QuantitySpinBox::valueChanged), box,
                        [box](const Base::Quantity& value) {
                            if (box->value().getValue() != value.getValue()) {
                                const QSignalBlocker quiet(box);
                                box->setValue(value);
                            }
                        });
                connect(box, &Gui::QuantitySpinBox::returnPressed, this, [] {
                    QTimer::singleShot(0, [] { Gui::Control().accept(); });
                });
                mirror = box;
            }
            else if (auto* count = qobject_cast<Gui::UIntSpinBox*>(field)) {
                // FreeCAD's count (a pattern's): unsigned, kept shifted inside Qt's box, so read and set as its own
                auto* box = new QSpinBox(bar);
                box->setRange(static_cast<int>(std::min<uint>(count->minimum(), INT_MAX)),
                              static_cast<int>(std::min<uint>(count->maximum(), INT_MAX)));
                box->setValue(static_cast<int>(count->value()));
                box->setMinimumWidth(70);
                QPointer<Gui::UIntSpinBox> source(count);
                connect(box, qOverload<int>(&QSpinBox::valueChanged), this, [source](int value) {
                    if (source && value >= 0 && source->value() != static_cast<uint>(value)) {
                        source->setValue(static_cast<uint>(value));
                    }
                });
                connect(count, &Gui::UIntSpinBox::unsignedChanged, box, [box](uint value) {
                    if (box->value() != static_cast<int>(value)) {
                        const QSignalBlocker quiet(box);
                        box->setValue(static_cast<int>(value));
                    }
                });
                mirror = box;
            }
            else if (auto* count = qobject_cast<QSpinBox*>(field)) {
                auto* box = new QSpinBox(bar);
                box->setRange(count->minimum(), count->maximum());
                box->setValue(count->value());
                box->setMinimumWidth(70);
                QPointer<QSpinBox> source(count);
                connect(box, qOverload<int>(&QSpinBox::valueChanged), this, [source](int value) {
                    if (source && source->value() != value) {
                        source->setValue(value);
                    }
                });
                connect(count, qOverload<int>(&QSpinBox::valueChanged), box, [box](int value) {
                    if (box->value() != value) {
                        const QSignalBlocker quiet(box);
                        box->setValue(value);
                    }
                });
                mirror = box;
            }
            if (!mirror) {
                continue;
            }
            mirror->setObjectName(objectName);
            mirror->setToolTip(tip);
            auto* label = new QLabel(tip, bar);
            label->setObjectName(objectName + QStringLiteral("Label"));
            for (QWidget* shown : {mirror, static_cast<QWidget*>(label)}) {
                shown->setVisible(!field->isHidden());
            }
            row->addWidget(label);
            row->addWidget(mirror);
            field->installEventFilter(this);
            mirrors.push_back({QPointer<QWidget>(field), QPointer<QWidget>(mirror), QPointer<QWidget>(label)});
        }
    }

    // Flip on the toolbar: the panel's check box (both ways), or its button pressed each time
    void addBarFlip(QHBoxLayout* row)
    {
        QWidget* control = named(spec.flip);
        if (!control) {
            return;
        }
        const Choice flip {"flipped", "Flip", "Flip", "Flip: the other way"};
        QToolButton* b = button(bar, QStringLiteral("studioBarFlip"), flip, false);
        row->addWidget(separator(bar));
        row->addWidget(b);
        if (auto* check = qobject_cast<QCheckBox*>(control)) {
            b->setChecked(check->isChecked());
            QPointer<QCheckBox> source(check);
            connect(b, &QToolButton::toggled, this, [source](bool on) {
                if (source && source->isChecked() != on) {
                    source->setChecked(on);
                }
            });
            connect(check, &QCheckBox::toggled, b, [b](bool on) {
                if (b->isChecked() != on) {
                    const QSignalBlocker quiet(b);
                    b->setChecked(on);
                }
            });
        }
        else if (auto* press = qobject_cast<QAbstractButton*>(control)) {
            if (!press->icon().isNull()) {
                // the panel's own button in Studio's drawing too, not FreeCAD's blue arrows (engine batch 8: the
                // user saw an icon in Circular Pattern in FreeCAD's old colors)
                press->setIcon(QIcon(icon(flip.key)));
            }
            b->setCheckable(false);
            QPointer<QAbstractButton> source(press);
            connect(b, &QToolButton::clicked, this, [source] {
                if (source) {
                    source->click();
                }
            });
        }
    }

    void placeSoon()
    {
        if (!placing) {
            placing = true;
            QTimer::singleShot(0, this, [this] {
                placing = false;
                place();
            });
        }
    }

    // At the bottom of the 3D view, in the middle of what the Tasks panel leaves of it
    void place()
    {
        if (!bar) {
            return;
        }
        Gui::MainWindow* main = Gui::getMainWindow();
        QWidget* area = main->getMdiArea()->viewport();
        const QRect view(area->mapTo(main, QPoint(0, 0)), area->size());
        int right = view.right();
        auto* panel = main->findChild<QTabWidget*>(QStringLiteral("OverlayRight"));
        if (panel && panel->isVisible()) {
            const int left = panel->mapTo(main, QPoint(0, 0)).x();
            if (left > view.left() && left < right) {
                right = left - 8;
            }
        }
        const int room = right - view.left() - 16;
        rows->setDirection(QBoxLayout::LeftToRight);  // one row if it fits, else two
        middle->setVisible(true);
        rows->activate();
        if (bar->sizeHint().width() > room) {
            rows->setDirection(QBoxLayout::TopToBottom);
            middle->setVisible(false);
            rows->activate();
        }
        bar->adjustSize();
        const QSize size = bar->size();
        const int x = view.left() + std::max(8, (right - view.left() - size.width()) / 2);
        const int y = view.bottom() - size.height() - 12;
        bar->move(x, y);
        bar->raise();
    }

    void pickDirection(int id)
    {
        switch (id) {
            case OneWay:
                sides->setCurrentIndex(sidesOne);
                reversed->setChecked(false);
                break;
            case Flipped:
                sides->setCurrentIndex(sidesOne);
                reversed->setChecked(true);
                break;
            case Symmetric:
                sides->setCurrentIndex(sidesSymmetric);
                break;
            case TwoWays:
                sides->setCurrentIndex(sidesTwo);
                break;
            default:
                break;
        }
        followDirection();
    }

    void followDirection()
    {
        if (!sides || !reversed) {
            return;
        }
        const int index = sides->currentIndex();
        const int id = index == sidesSymmetric ? Symmetric
            : index == sidesTwo                ? TwoWays
            : reversed->isChecked()            ? Flipped
                                               : OneWay;
        for (QButtonGroup* group : {panelDirections, barDirections}) {
            if (group && group->button(id)) {
                group->button(id)->setChecked(true);
            }
        }
        if (labelLength) {
            labelLength->setText(id == TwoWays ? spec.twoWaysA : spec.oneWay);
        }
        placeSoon();
    }

    // Cut and Intersect are one feature (a Pocket and its operation); Join is another
    bool sameFeature(const QString& key) const
    {
        const QString join = QStringLiteral("join");
        return key == output || (key != join && output != join);
    }

    void checkOutput()
    {
        for (QButtonGroup* group : {panelOutputs, barOutputs}) {
            if (!group) {
                continue;
            }
            for (int i = 0; i < 3; ++i) {
                QAbstractButton* b = group->button(i);
                const QString key = QString::fromUtf8(outputs[i].key);
                b->setChecked(output == key);
                const bool allowed = canSwitch || sameFeature(key);
                b->setEnabled(allowed);
                b->setToolTip(
                    allowed ? QString::fromUtf8(outputs[i].tip) : QStringLiteral("Only while making a new one")
                );
            }
        }
    }

    void pickOutput(int id)
    {
        const QString key = QString::fromUtf8(outputs[id].key);
        if (key != output && sameFeature(key)) {  // the Pocket's operation, set here as a pick in its list
            if (auto* operation = qobject_cast<QComboBox*>(named("comboOperation"))) {
                const int index = key == QStringLiteral("intersect") ? 1 : 0;
                operation->setCurrentIndex(index);
                Q_EMIT operation->activated(index);
                output = key;
            }
        }
        const bool other = key != output;
        checkOutput();  // shows what the feature is until it changes
        if (outputCallback == nullptr || (other && !canSwitch)) {
            return;
        }
        Base::PyGILStateLocker lock;
        PyObject* result = PyObject_CallFunction(outputCallback, "s", outputs[id].key);
        if (result == nullptr) {
            PyErr_Print();
        }
        else {
            Py_DECREF(result);
        }
    }

    QPointer<QWidget> form;
    QString output;
    bool canSwitch;
    std::map<std::string, QString> icons;
    PanelLayout spec;
    QBoxLayout* layout = nullptr;
    QComboBox* sides = nullptr;
    QCheckBox* reversed = nullptr;
    QPointer<Gui::QuantitySpinBox> length;
    QPointer<QLabel> labelLength;
    QButtonGroup* panelDirections = nullptr;
    QButtonGroup* panelOutputs = nullptr;
    QButtonGroup* barDirections = nullptr;
    QButtonGroup* barOutputs = nullptr;
    QPointer<QFrame> bar;
    QBoxLayout* rows = nullptr;  // the bar's two halves
    QFrame* middle = nullptr;  // the line between them, side by side
    QPointer<Gui::QuantitySpinBox> barLength;
    struct Mirror
    {
        QPointer<QWidget> field;  // the panel's
        QPointer<QWidget> box;  // the bar's
        QPointer<QWidget> label;  // the bar's, before it
    };
    std::vector<Mirror> mirrors;
    bool placing = false;
};
}  // namespace

bool restyleExtrude(
    const QString& output,
    bool canSwitch,
    const std::map<std::string, QString>& icons,
    const PanelLayout& layout
)
{
    Gui::TaskView::TaskView* tasks = Gui::Control().taskPanel();
    if (tasks == nullptr) {
        return false;
    }
    // The panel's form: above the marker (and Studio's own rows once reorganized). A panel just closed can
    // linger until Qt deletes it: the one not reorganized yet is the new one.
    bool found = false;
    for (QWidget* marker : tasks->findChildren<QWidget*>(layout.marker)) {
        QWidget* form = marker->parentWidget();
        while (form && form->objectName().startsWith(QStringLiteral("studio"))) {
            form = form->parentWidget();
        }
        if (form == nullptr) {
            continue;
        }
        found = true;
        if (form->findChild<QObject*>(QStringLiteral("studioExtrudeTools"), Qt::FindDirectChildrenOnly) == nullptr) {
            new ExtrudeTools(form, output, canSwitch, icons, layout);
            return true;
        }
    }
    return found;
}

void setExtrudeOutputCallback(PyObject* callback)
{
    Py_XINCREF(callback);
    outputCallback = callback;  // the one before stays: kept for the app's life
}

}  // namespace StudioGui
