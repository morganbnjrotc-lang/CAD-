// SPDX-License-Identifier: LGPL-2.1-or-later
//
// StudioGui: Studio's C++ helpers for the shell, where FreeCAD offers no Python API, or where Python
// can't safely reach (see style_panels). See docs/adr/0007-lazy-loading-command-catalog.md.

#include <algorithm>
#include <cmath>
#include <map>
#include <memory>
#include <optional>
#include <set>
#include <string>

#include <QAbstractButton>
#include <QAbstractItemView>
#include <QAbstractSlider>
#include <QAbstractSpinBox>
#include <QAction>
#include <QApplication>
#include <QBuffer>
#include <QColor>
#include <QComboBox>
#include <QSpinBox>
#include <QTreeWidget>
#include <QCursor>
#include <QIcon>
#include <QImage>
#include <QKeyEvent>
#include <QLabel>
#include <QLineEdit>
#include <QMap>
#include <QMdiArea>
#include <QMenu>
#include <QMouseEvent>
#include <QPainter>
#include <QContextMenuEvent>
#include <QGraphicsProxyWidget>
#include <QGraphicsScene>
#include <QGraphicsView>
#include <QPlainTextEdit>
#include <QPointer>
#include <QStatusBar>
#include <QSvgRenderer>
#include <QTabBar>
#include <QScrollArea>
#include <QScrollBar>
#include <QTabWidget>
#include <QTextDocumentFragment>
#include <QTextEdit>
#include <QTimer>
#include <QToolButton>
#include <QTreeView>
#include <QWheelEvent>

#include <CXX/Extensions.hxx>

#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/Interpreter.h>
#include <Base/PlacementPy.h>
#include <Base/PyObjectBase.h>  // PyMOD_INIT_FUNC
#include <Base/Sequencer.h>
#include <Base/ServiceProvider.h>
#include <Base/Type.h>
#include <Inventor/SbPlane.h>
#include <Inventor/SbViewportRegion.h>
#include <Inventor/SoPath.h>
#include <Inventor/SoPickedPoint.h>
#include <Inventor/SoRenderManager.h>
#include <Inventor/actions/SoGetBoundingBoxAction.h>
#include <Inventor/actions/SoRayPickAction.h>
#include <Inventor/actions/SoSearchAction.h>
#include <Inventor/annex/FXViz/nodes/SoShadowDirectionalLight.h>
#include <Inventor/annex/FXViz/nodes/SoShadowGroup.h>
#include <Inventor/annex/FXViz/nodes/SoShadowStyle.h>
#include <Inventor/events/SoLocation2Event.h>
#include <Inventor/events/SoMouseButtonEvent.h>
#include <Inventor/nodes/SoEventCallback.h>
#include <Inventor/nodes/SoClipPlane.h>
#include <Inventor/nodes/SoCoordinate3.h>
#include <Inventor/nodes/SoFaceSet.h>
#include <Inventor/nodes/SoGroup.h>
#include <Inventor/nodes/SoMaterial.h>
#include <Inventor/nodes/SoMaterialBinding.h>
#include <Inventor/nodes/SoNormal.h>
#include <Inventor/nodes/SoNormalBinding.h>
#include <Inventor/nodes/SoSeparator.h>
#include <Inventor/nodes/SoShapeHints.h>
#include <Inventor/nodes/SoSwitch.h>
#include <Inventor/sensors/SoNodeSensor.h>

#include <Base/Placement.h>
#include <Base/Rotation.h>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>

#include <Gui/Action.h>
#include <Gui/Application.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Command.h>
#include <Gui/Control.h>
#include <Gui/Document.h>
#include <Gui/InputHintWidget.h>
#include <Mod/Part/App/TopoShapePy.h>
#include <Gui/MainWindow.h>
#include <Gui/NaviCube.h>
#include <Gui/OverlayManager.h>
#include <Gui/Inventor/Draggers/SoLinearDragger.h>
#include <Gui/PrefWidgets.h>
#include <Gui/PythonWrapper.h>
#include <Gui/Selection/Selection.h>
#include <Gui/Selection/SoFCUnifiedSelection.h>  // SoHighlightElementAction
#include <Gui/Utilities.h>  // Base::Color as Coin's SbColor
#include <Gui/QuantitySpinBox.h>
#include <Gui/SpinBox.h>
#include <Gui/StyleParameters/ParameterManager.h>
#include <Gui/TaskView/TaskView.h>
#include <Gui/View3DInventor.h>
#include <Gui/View3DInventorViewer.h>
#include <Gui/ViewProvider.h>
#include <Gui/ViewProviderDocumentObject.h>
#include <Gui/Workbench.h>
#include <Gui/WorkbenchManager.h>

#include "ConsoleListener.h"
#include "Contact.h"
#include "ExtrudeTools.h"
#include "InchInput.h"

namespace StudioGui
{

namespace
{
bool isTextInput(QWidget* widget)
{
    if (qobject_cast<QLineEdit*>(widget) || qobject_cast<QTextEdit*>(widget)
        || qobject_cast<QPlainTextEdit*>(widget) || qobject_cast<QAbstractSpinBox*>(widget)) {
        return true;
    }
    auto* combo = qobject_cast<QComboBox*>(widget);
    return combo && combo->isEditable();
}

// A slider, a list or a tree, a drop-down or a row of tabs moves by Home, End, the arrows and Page Up/Down: while
// it has the keyboard they are its, not the keymap's (Play's slider clicked, Home took the camera to its home view
// and left the slider where it was: engine batch 10, POLISH #166). Shift (to pick a run) is the widget's too.
bool movesByKey(QWidget* widget, const QKeyEvent* key)
{
    if (!widget || key->modifiers() & (Qt::ControlModifier | Qt::AltModifier | Qt::MetaModifier)) {
        return false;
    }
    switch (key->key()) {
        case Qt::Key_Home:
        case Qt::Key_End:
        case Qt::Key_Left:
        case Qt::Key_Right:
        case Qt::Key_Up:
        case Qt::Key_Down:
        case Qt::Key_PageUp:
        case Qt::Key_PageDown:
            break;
        default:
            return false;
    }
    return qobject_cast<QAbstractSlider*>(widget) || qobject_cast<QAbstractItemView*>(widget)
        || qobject_cast<QComboBox*>(widget) || qobject_cast<QTabBar*>(widget);
}

// A table whose cell starts being typed in at any key, as a spreadsheet's does: the keys that type are its, and
// Return, its way to the next cell (a spreadsheet's cell picked, Stroke typed: S opened the search for tools, and E
// would start Extrude: engine batch 11, POLISH #179). Ctrl and Alt keys are still the keymap's. The key that opens
// a cell's box comes twice: the table hands it to the box, then lets it go on to the window, the box having the focus.
bool typesInto(QWidget* focus, const QKeyEvent* key)
{
    auto* view = qobject_cast<QAbstractItemView*>(focus);
    const bool typing = !view && isTextInput(focus);  // in a cell's box, if a table holds it
    for (QWidget* up = typing ? focus->parentWidget() : nullptr; up && !view; up = up->parentWidget()) {
        view = qobject_cast<QAbstractItemView*>(up);
    }
    if (!view || !(view->editTriggers() & QAbstractItemView::AnyKeyPressed) || !view->model()
        || key->modifiers() & (Qt::ControlModifier | Qt::AltModifier | Qt::MetaModifier)) {
        return false;
    }
    const QModelIndex cell = view->currentIndex();
    if (!typing && (!cell.isValid() || !(view->model()->flags(cell) & Qt::ItemIsEditable))) {
        return false;
    }
    if (key->key() == Qt::Key_Return || key->key() == Qt::Key_Enter) {
        return true;
    }
    const QString text = key->text();
    return !text.isEmpty() && text.at(0).isPrint();
}

// A widget held in a graphics view's scene, as FreeCAD's spreadsheet holds its table to zoom it (ZoomableView): the
// view has the keyboard and hands the keys on to it. The widget in there that takes them; else `focus` itself.
QWidget* keyboardHolder(QWidget* focus)
{
    auto* graphics = qobject_cast<QGraphicsView*>(focus);
    QGraphicsItem* item = graphics && graphics->scene() ? graphics->scene()->focusItem() : nullptr;
    auto* proxy = item ? qgraphicsitem_cast<QGraphicsProxyWidget*>(item) : nullptr;
    QWidget* inside = proxy ? proxy->widget() : nullptr;
    if (!inside) {
        return focus;
    }
    QWidget* held = inside->focusWidget();
    return held ? held : inside;
}

// Synthetic input for tests (PLAN 3.2): the active 3D view's viewer, and keys by character.
Gui::View3DInventorViewer* activeViewer()
{
    Gui::MainWindow* main = Gui::getMainWindow();
    auto* view = main ? dynamic_cast<Gui::View3DInventor*>(main->activeWindow()) : nullptr;
    if (!view) {
        throw Py::RuntimeError("no 3D view is active");
    }
    return view->getViewer();
}

int keyForCharacter(QChar c)
{
    if (c >= QLatin1Char('0') && c <= QLatin1Char('9')) {
        return Qt::Key_0 + (c.unicode() - '0');
    }
    if (c.isLetter() && c.toUpper() >= QLatin1Char('A') && c.toUpper() <= QLatin1Char('Z')) {
        return Qt::Key_A + (c.toUpper().unicode() - 'A');
    }
    switch (c.unicode()) {
        case '.':
            return Qt::Key_Period;
        case ',':
            return Qt::Key_Comma;
        case ' ':
            return Qt::Key_Space;
        case '-':
            return Qt::Key_Minus;
        case '"':
            return Qt::Key_QuoteDbl;
        case '/':
            return Qt::Key_Slash;  // fractions, 1 1/4 (engine batch 1)
        case '&':
            return Qt::Key_Ampersand;  // a name, A&B (engine batch 11)
        case '=':
            return Qt::Key_Equal;  // a formula, =Spreadsheet.Bore (engine batch 11)
        case '+':
            return Qt::Key_Plus;
        case '*':
            return Qt::Key_Asterisk;
        case '(':
            return Qt::Key_ParenLeft;
        case ')':
            return Qt::Key_ParenRight;
        case '_':
            return Qt::Key_Underscore;
        default:
            return 0;
    }
}

int keyForName(const QString& name)
{
    static const QMap<QString, int> keys {
        {QStringLiteral("Tab"), Qt::Key_Tab},
        {QStringLiteral("Return"), Qt::Key_Return},
        {QStringLiteral("Escape"), Qt::Key_Escape},
        {QStringLiteral("Backspace"), Qt::Key_Backspace},
        {QStringLiteral("Delete"), Qt::Key_Delete},
        {QStringLiteral("F2"), Qt::Key_F2},
    };
    return keys.value(name, 0);
}

// Where keys go: the main window's focus widget (set even while the window isn't active, as when the
// screen is locked). A spin box's inner line edit forwards to the spin box, which FreeCAD's on-view
// size boxes watch.
QWidget* keyTarget()
{
    Gui::MainWindow* main = Gui::getMainWindow();
    QWidget* target = main ? main->focusWidget() : nullptr;
    if (target && qobject_cast<QLineEdit*>(target)
        && qobject_cast<QAbstractSpinBox*>(target->parentWidget())) {
        target = target->parentWidget();
    }
    return target;
}

// A field the user can use: on screen, or in the Tasks panel and shown with it. The panel shows only while
// a task is open (PLAN 3.10) and slides in, so right after a task starts its fields aren't visible yet.
bool inUse(QWidget* field)
{
    if (field->isVisible()) {
        return true;
    }
    QWidget* tasks = Gui::Control().taskPanel();
    return tasks && tasks->isAncestorOf(field) && field->isVisibleTo(tasks);
}

// Typing into a size box replaces its whole text, unit included, as in Fusion (PLAN 3.2, 3.5). FreeCAD
// selects only the number ("1.52| in|"): "50 mm" typed became "50 mm in". In the sketch tools' boxes in
// the 3D view (which re-select the number as they follow the mouse) Tab took that as 50 in; in a task
// panel's box (Pad's length) Return ignored it. On the first key typed while the number is selected,
// everything is selected instead; the key then replaces it, and a bare number reads in the user's units.
// A click into a number box selects its number too, as Fusion's and Inventor's do: Qt put the keys where the
// click landed (engine batch 8: Count 2, a click in it, 5 typed, and the flywheel got 25 spoke windows; a 3D
// Spline point's X clicked, -30 typed, and the point went to -787 mm). After the press has put the cursor there.
class SizeBoxTyping: public QObject
{
public:
    bool eventFilter(QObject* watched, QEvent* event) override
    {
        if (event->type() == QEvent::FocusIn
            && static_cast<QFocusEvent*>(event)->reason() == Qt::MouseFocusReason) {
            if (auto* box = qobject_cast<QAbstractSpinBox*>(watched)) {
                QPointer<QAbstractSpinBox> held(box);
                QTimer::singleShot(0, this, [held] {
                    if (auto* size = qobject_cast<Gui::QuantitySpinBox*>(held.data())) {
                        size->selectNumber();
                    }
                    else if (held) {
                        held->selectAll();
                    }
                });
            }
            return false;
        }
        if (event->type() != QEvent::KeyPress || !watched->inherits("Gui::QuantitySpinBox")) {
            return false;
        }
        auto* key = static_cast<QKeyEvent*>(event);
        const QString text = key->text();
        if (text.isEmpty() || !text.at(0).isPrint()
            || (key->modifiers() & (Qt::ControlModifier | Qt::AltModifier))) {
            return false;
        }
        auto* box = static_cast<QWidget*>(watched);
        auto* edit = box->findChild<QLineEdit*>();
        if (!edit || !edit->hasSelectedText() || edit->selectedText() == edit->text()) {
            return false;
        }
        edit->selectAll();
        return false;  // the key goes on and replaces the selection
    }
};

// FreeCAD's panels as Studio styles them (docs/adr/0010, studio/shell/appearance.py).
const char* const PropertyEditorClass = "Gui::PropertyEditor::PropertyEditor";
const char* const OriginalIcon = "studioOriginalIcon";

QList<QTreeView*> propertyEditors(QWidget* main)
{
    QList<QTreeView*> editors;
    for (auto* view : main->findChildren<QTreeView*>()) {
        if (view->inherits(PropertyEditorClass)) {
            editors.append(view);
        }
    }
    return editors;
}

/// The actions behind the float, overlay and close buttons in panel title bars. FreeCAD's panel
/// manager owns them; one action serves every panel.
std::set<QAction*> titleActions(QWidget* main)
{
    static const QStringList names {
        QStringLiteral("OBTN Float"),
        QStringLiteral("OBTN Overlay"),
        QStringLiteral("OBTN Close"),
    };
    std::set<QAction*> actions;
    for (auto* button : main->findChildren<QToolButton*>()) {
        QAction* action = button->defaultAction();
        if (action && names.contains(action->data().toString())) {
            actions.insert(action);
        }
    }
    return actions;
}

QIcon tinted(const QIcon& icon, const QColor& color)
{
    QPixmap pixmap = icon.pixmap(32, 32);
    if (pixmap.isNull()) {
        return icon;
    }
    QPainter painter(&pixmap);
    painter.setCompositionMode(QPainter::CompositionMode_SourceIn);
    painter.fillRect(pixmap.rect(), color);
    painter.end();
    return QIcon(pixmap);
}

/// An SVG drawn at `size` logical pixels for the screen's scale. Qt's renderer directly: FreeCAD's
/// pixmapFromSvg costs ~0.45 ms a drawing at startup (file checks, string round trips, log blocking).
QPixmap drawing(const QString& path, int size)
{
    QSvgRenderer renderer(path);
    if (!renderer.isValid()) {
        return {};
    }
    const qreal scale = qApp->devicePixelRatio();
    QImage image(QSize(size, size) * scale, QImage::Format_ARGB32_Premultiplied);
    image.fill(Qt::transparent);
    QPainter painter(&image);
    renderer.render(&painter);
    painter.end();
    QPixmap pixmap = QPixmap::fromImage(image);
    pixmap.setDevicePixelRatio(scale);
    return pixmap;
}

Py::String colorName(const QColor& color)
{
    return Py::String(color.name().toUpper().toStdString());
}
}  // namespace

/// Application-wide event filter for Studio's keyboard shortcuts (docs/adr/0008). Every event of
/// the app passes through it, so it stays in C++: only key events for widgets of the main window
/// that aren't text fields, with no modal dialog open, reach the Python callback
/// callback(event_type, key, modifiers) -> bool "claimed". A claimed ShortcutOverride is accepted,
/// so Qt doesn't treat the key as a shortcut and the key press comes next.
class KeyEventGate: public QObject
{
public:
    explicit KeyEventGate(const Py::Object& callback)
        : callback(callback)
    {}

    bool eventFilter(QObject* watched, QEvent* event) override
    {
        const QEvent::Type type = event->type();
        if ((type != QEvent::ShortcutOverride && type != QEvent::KeyPress) || !watched->isWidgetType()) {
            return false;
        }
        auto* widget = static_cast<QWidget*>(watched);
        auto* keyEvent = static_cast<QKeyEvent*>(event);
        // A text field's Return is its "done", also when the field lets it go on to its parent, as a
        // line edit does: the Model tree's name box's Enter started the last tool again (POLISH #80).
        // Other keys a field passes on are meant for the keys: a sketch's size boxes pass letters on (X).
        const bool done = keyEvent->key() == Qt::Key_Return || keyEvent->key() == Qt::Key_Enter;
        // Keys a widget lets go on reach its parents, up to the main window: the focus widget is the one they're for
        QWidget* windowFocus = widget->window()->focusWidget();
        // and through a graphics view, the widget its scene holds (a spreadsheet's table: POLISH #179)
        QWidget* focus = keyboardHolder(windowFocus);
        if (isTextInput(widget) || (focus != windowFocus && isTextInput(focus)) || movesByKey(focus, keyEvent)
            || typesInto(focus, keyEvent)
            || (done && isTextInput(QApplication::focusWidget()))
            || QApplication::activeModalWidget() || widget->window() != Gui::getMainWindow()) {
            return false;
        }
        Base::PyGILStateLocker lock;
        try {
            Py::Tuple args(3);
            args.setItem(0, Py::Long(static_cast<long>(type)));
            args.setItem(1, Py::Long(static_cast<long>(keyEvent->key())));
            args.setItem(2, Py::Long(static_cast<long>(keyEvent->modifiers().toInt())));
            const bool claimed = Py::Callable(callback).apply(args).isTrue();
            if (claimed && type == QEvent::ShortcutOverride) {
                event->accept();
            }
            return claimed;
        }
        catch (Py::Exception&) {
            Base::PyException error;  // takes the pending Python error
            error.reportException();
            return false;
        }
    }

private:
    Py::Object callback;
};

/// Calls back once the left mouse button has been let go in the main window and the release has been
/// handled: by then Part Design's drag arrow has finished its drag (PLAN 3.5, extrude or cut by
/// direction). One call per release, however many widgets the release passes through.
class MouseReleaseWatch: public QObject
{
public:
    explicit MouseReleaseWatch(const Py::Object& callback)
        : callback(callback)
    {}

    bool eventFilter(QObject* watched, QEvent* event) override
    {
        if (event->type() == QEvent::MouseButtonRelease && !pending && watched->isWidgetType()
            && static_cast<QMouseEvent*>(event)->button() == Qt::LeftButton
            && static_cast<QWidget*>(watched)->window() == Gui::getMainWindow()) {
            pending = true;
            QTimer::singleShot(0, this, [this] { tell(); });
        }
        return false;
    }

    /// Lets go of the callback now, from Python (the GIL held): the watch itself is deleted later, from
    /// Qt's event loop, where dropping a Python object would be without the GIL.
    void release()
    {
        callback = Py::None();
    }

private:
    /// FreeCAD at work: a progress bar (it handles events in the middle of the work) or a recompute.
    static bool busy()
    {
        if (Base::SequencerBase::Instance().isRunning()) {
            return true;
        }
        for (App::Document* doc : App::GetApplication().getDocuments()) {
            if (doc->testStatus(App::Document::Recomputing)) {
                return true;
            }
        }
        return false;
    }

    void tell()
    {
        // Not in the middle of FreeCAD's work: the click on Extrude's Flipped recomputed the extrude, long enough on
        // the engine's cylinder for the progress bar, and the callback works out shapes too (the extrude's tool
        // against the part): a second OpenCASCADE boolean inside the first waited for the first one's threads,
        // which waited for it, and the app froze (engine batch 4). Once FreeCAD is done.
        if (busy()) {
            QTimer::singleShot(100, this, [this] { tell(); });
            return;
        }
        pending = false;
        Base::PyGILStateLocker lock;
        if (callback.isNone()) {
            return;  // stopped since the release
        }
        try {
            Py::Callable(callback).apply(Py::Tuple());
        }
        catch (Py::Exception&) {
            Base::PyException error;  // takes the pending Python error
            error.reportException();
        }
    }

    Py::Object callback;
    bool pending = false;
};

/// Calls back when the Tasks panel may need another height (PLAN 3.10, engine batch 1): a task opened or
/// ended (`changed`, on the task view's signal), or the task changed what it shows (its content asked for
/// a new layout: a section opened, a field appeared). Once per turn of the event loop. The callback is
/// kept for the life of the app: the watch goes with the task view, at exit, without the GIL.
class TasksWatch: public QObject
{
public:
    explicit TasksWatch(Gui::TaskView::TaskView* tasks)
        : QObject(tasks)
        , tasks(tasks)
    {}

    /// The Python callable to call (the GIL held); a new one replaces it.
    void setCallback(PyObject* function)
    {
        Py_XINCREF(function);
        callback = function;  // the one before stays referenced: never released, see above
    }

    void changed()
    {
        auto* page = qobject_cast<Gui::TaskView::TaskPanel*>(tasks->currentWidget());
        if (page != nullptr && page->scrollArea->widget() != nullptr) {
            page->scrollArea->widget()->installEventFilter(this);  // Qt installs a filter once per object
        }
        if (auto* panel = Gui::getMainWindow()->findChild<QTabWidget*>(QStringLiteral("OverlayRight"))) {
            panel->installEventFilter(this);  // it shows: sizes measured before it did are stale
        }
        tellSoon();
    }

    bool eventFilter(QObject* watched, QEvent* event) override
    {
        if (event->type() == QEvent::LayoutRequest || event->type() == QEvent::Show) {
            tellSoon();
        }
        return QObject::eventFilter(watched, event);
    }

private:
    void tellSoon()
    {
        if (!pending) {
            pending = true;
            QTimer::singleShot(0, this, [this] { tell(); });
        }
    }

    void tell()
    {
        pending = false;
        if (callback == nullptr) {
            return;
        }
        Base::PyGILStateLocker lock;
        try {
            Py::Callable(callback).apply(Py::Tuple());
        }
        catch (Py::Exception&) {
            Base::PyException error;  // takes the pending Python error
            error.reportException();
        }
    }

    Gui::TaskView::TaskView* tasks;
    PyObject* callback = nullptr;
    bool pending = false;
};

/// Gives the Tasks panel's field the keys back once FreeCAD has put its floating panels back (PLAN 3.10, engine
/// batch 1). Studio sizes the panel through FreeCAD's settings for it, and FreeCAD answers each written setting by
/// taking every floating panel out and putting it back 100 ms later (OverlayManager's reload): the field that had
/// the keys (Extrude's length, as a task opens) lost them to the 3D view. `hold()` opens a short window after a
/// write; a field of the panel that loses the keys to something outside the panel in that window gets them back.
class TasksFocusKeeper: public QObject
{
public:
    explicit TasksFocusKeeper(QObject* parent)
        : QObject(parent)
    {
        window.setSingleShot(true);
        window.setInterval(WindowMs);
        QObject::connect(&window, &QTimer::timeout, this, [this] { giveBack(true); });
        QObject::connect(qApp, &QApplication::focusChanged, this, [this](QWidget* old, QWidget* now) {
            if (window.isActive() && inTasks(old) && !inTasks(now)) {
                lost = old;
                // FreeCAD puts the panel back in the same turn of the event loop: as soon as it shows again
                QTimer::singleShot(0, this, [this] { giveBack(false); });
            }
        });
    }

    void hold()
    {
        window.start();  // FreeCAD's reload comes 100 ms after the last write
    }

private:
    static constexpr int WindowMs = 400;

    /// In the Tasks panel, a task open: an empty panel holding the keys would never hide (follow_tasks).
    static bool inTasks(QWidget* widget)
    {
        Gui::TaskView::TaskView* tasks = Gui::Control().taskPanel();
        return widget != nullptr && tasks != nullptr && !tasks->isEmpty(false) && tasks->isAncestorOf(widget);
    }

    /// `last`: the window has ended, so a field that isn't back yet is let go.
    void giveBack(bool last)
    {
        QWidget* field = lost;
        if (field == nullptr || !inTasks(field) || inTasks(qApp->focusWidget())) {
            lost = nullptr;
            return;
        }
        if (!field->isVisible()) {
            if (last) {
                lost = nullptr;
            }
            return;  // not back yet: tried again when the window ends
        }
        lost = nullptr;
        field->setFocus(Qt::OtherFocusReason);
        auto* edit = qobject_cast<QLineEdit*>(field);
        if (edit == nullptr) {
            if (auto* spinBox = qobject_cast<QAbstractSpinBox*>(field)) {
                spinBox->selectAll();  // as a field given the keys shows it: typing replaces the value
            }
        }
        else {
            edit->selectAll();
        }
    }

    QTimer window;
    QPointer<QWidget> lost;
};

/// Right-click on a size box in the task panel: FreeCAD's items, then Studio's (PLAN 3.6, Make
/// Default). `items(field, value)` gives Studio's labels for that box (none: FreeCAD's own menu as
/// before); `chosen(field, label, value)` is called when one is picked. Values are in the box's unit's
/// base (mm, degrees). FreeCAD's PrefQuantitySpinBox builds its menu inside its own handler with no
/// way to add to it, so Studio shows the menu instead: the box's recent values and Save Value, the
/// text field's Edit menu, then Studio's items. The menu doesn't wait (popup, not exec).
class FieldMenuGate: public QObject
{
public:
    FieldMenuGate(const Py::Object& items, const Py::Object& chosen)
        : items(items)
        , chosen(chosen)
    {}

    bool eventFilter(QObject* watched, QEvent* event) override
    {
        if (event->type() != QEvent::ContextMenu || !watched->isWidgetType()) {
            return false;
        }
        auto* box = qobject_cast<Gui::QuantitySpinBox*>(watched);
        if (!box && watched->parent()) {  // the box's own text field
            box = qobject_cast<Gui::QuantitySpinBox*>(watched->parent());
        }
        Gui::TaskView::TaskView* tasks = Gui::Control().taskPanel();
        if (!box || box->objectName().isEmpty() || !tasks || !tasks->isAncestorOf(box) || items.isNone()) {
            return false;
        }
        const std::string field = box->objectName().toStdString();
        const double value = box->rawValue();
        std::vector<std::string> labels;
        {
            Base::PyGILStateLocker lock;
            try {
                Py::Tuple args(2);
                args.setItem(0, Py::String(field));
                args.setItem(1, Py::Float(value));
                Py::Sequence result(Py::Callable(items).apply(args));
                for (Py::Sequence::size_type i = 0; i < result.length(); ++i) {
                    labels.push_back(Py::String(result[i]).as_std_string("utf-8"));
                }
            }
            catch (Py::Exception&) {
                Base::PyException error;
                error.reportException();
                return false;
            }
        }
        if (labels.empty()) {
            return false;
        }
        showMenu(box, labels, static_cast<QContextMenuEvent*>(event)->globalPos());
        return true;
    }

    /// Lets go of the callbacks now, the GIL held (see MouseReleaseWatch::release).
    void release()
    {
        items = Py::None();
        chosen = Py::None();
    }

private:
    void showMenu(Gui::QuantitySpinBox* box, const std::vector<std::string>& labels, const QPoint& at)
    {
        auto* menu = new QMenu(box);
        menu->setAttribute(Qt::WA_DeleteOnClose);
        QPointer<Gui::QuantitySpinBox> target(box);
        if (auto* pref = qobject_cast<Gui::PrefQuantitySpinBox*>(box)) {
            const QStringList history = pref->getHistory();
            for (const QString& recent : history) {  // as FreeCAD's menu: the box takes the text
                menu->addAction(recent, menu, [target, recent] {
                    if (target) {
                        if (auto* edit = target->findChild<QLineEdit*>()) {
                            edit->setText(recent);
                        }
                    }
                });
            }
            if (!history.isEmpty()) {
                menu->addSeparator();
            }
            QPointer<Gui::PrefQuantitySpinBox> prefTarget(pref);
            menu->addAction(QObject::tr("Save Value"), menu, [prefTarget] {
                if (prefTarget) {
                    prefTarget->pushToHistory();
                }
            });
        }
        if (auto* edit = box->findChild<QLineEdit*>()) {
            QMenu* editMenu = edit->createStandardContextMenu();
            editMenu->setTitle(QObject::tr("Edit"));
            editMenu->setParent(menu, editMenu->windowFlags());
            menu->addMenu(editMenu);
        }
        menu->addSeparator();
        const std::string field = box->objectName().toStdString();
        for (const std::string& label : labels) {
            menu->addAction(QString::fromStdString(label), menu, [this, target, field, label] {
                if (!target || chosen.isNone()) {
                    return;
                }
                Base::PyGILStateLocker lock;
                try {
                    Py::Tuple args(3);
                    args.setItem(0, Py::String(field));
                    args.setItem(1, Py::String(label));
                    args.setItem(2, Py::Float(target->rawValue()));
                    Py::Callable(chosen).apply(args);
                }
                catch (Py::Exception&) {
                    Base::PyException error;
                    error.reportException();
                }
            });
        }
        menu->popup(at);
    }

    Py::Object items;
    Py::Object chosen;
};

/// One-click section view (PLAN 3.7): FreeCAD's clipping plane in a 3D view (toggleClippingPlane, no
/// manipulator), with the arrow Extrude drags (Gui::SoLinearDraggerContainer) on it to move the plane
/// along its normal. The view keeps the side the plane's normal points to; the arrow points the other
/// way, out of what is kept. The arrow goes just before the clipping plane in the view's scene, so it
/// isn't cut away itself.
class SectionView
{
public:
    bool on(Gui::View3DInventor* target, const SbVec3f& point, const SbVec3f& normal, float size)
    {
        off();
        Gui::View3DInventorViewer* viewer = target->getViewer();
        keep = normal;
        keep.normalize();
        base = point;
        viewer->toggleClippingPlane(1, false, true, placement(point));
        if (!findClipPlane(viewer)) {
            viewer->toggleClippingPlane(0);
            return false;
        }
        update(0.0F);
        view = target;

        arrow = new Gui::SoLinearDraggerContainer;
        arrow->ref();
        arrow->translation = base;
        arrow->setPointerDirection(-keep);
        Gui::SoLinearDragger* dragger = arrow->getDragger();
        dragger->labelVisible = false;
        dragger->instantiateBaseGeometry();
        const float scale = std::max(size / 20.0F, 0.05F);
        dragger->geometryScale = SbVec3f(scale, scale, scale);
        dragger->translationIncrement = std::max(size / 400.0F, 0.001F);  // smooth, not 1 mm steps
        auto* manager = Base::provideService<Gui::StyleParameters::ParameterManager>();
        if (manager) {  // the accent, as Extrude's arrow (Gui::LinearGizmo::updateColorTheme)
            const Gui::StyleParameters::ParameterDefinition<Base::Color> base {"LinearGizmoBaseColor", Base::Color(1.0F, 0.0F, 0.0F)};
            const Gui::StyleParameters::ParameterDefinition<Base::Color> active {"LinearGizmoActiveColor", Base::Color(1.0F, 1.0F, 0.0F)};
            dragger->color = manager->resolve(base).asValue<SbColor>();
            dragger->activeColor = manager->resolve(active).asValue<SbColor>();
        }
        dragger->addMotionCallback(&SectionView::dragged, this);
        parent->insertChild(arrow, parent->findChild(clip));
        return true;
    }

    void off()
    {
        if (view) {
            if (arrow && parent && parent->findChild(arrow) >= 0) {
                parent->removeChild(arrow);
            }
            view->getViewer()->toggleClippingPlane(0);
        }
        if (arrow) {
            arrow->getDragger()->removeMotionCallback(&SectionView::dragged, this);
            arrow->unref();
        }
        arrow = nullptr;
        clip = nullptr;
        parent = nullptr;
        view = nullptr;
    }

    bool isOn()
    {
        if (!view && (arrow || clip)) {
            off();  // its view was closed: FreeCAD deleted the plane with the view's scene
        }
        return view && clip;
    }

    SbVec3f point() const
    {
        return current;
    }

    SbVec3f normal() const
    {
        return keep;
    }

    /// As dragging the arrow by `distance` along itself would (tests).
    void drag(float distance)
    {
        if (arrow) {
            arrow->getDragger()->translation = SbVec3f(0.0F, distance, 0.0F);
            update(distance);
        }
    }

private:
    static void dragged(void* data, SoDragger* dragger)
    {
        auto* self = static_cast<SectionView*>(data);
        self->update(static_cast<Gui::SoLinearDragger*>(dragger)->translation.getValue()[1]);
    }

    void update(float along)
    {
        current = base - keep * along;  // the arrow points along -keep
        if (clip) {
            clip->plane.setValue(SbPlane(keep, current));
        }
    }

    /// The plane FreeCAD's toggleClippingPlane makes keeps the side of rotation * (0, 0, -1).
    Base::Placement placement(const SbVec3f& at) const
    {
        Base::Rotation turn(Base::Vector3d(0, 0, -1), Base::Vector3d(keep[0], keep[1], keep[2]));
        return Base::Placement(Base::Vector3d(at[0], at[1], at[2]), turn);
    }

    bool findClipPlane(Gui::View3DInventorViewer* viewer)
    {
        SoSearchAction search;
        search.setType(SoClipPlane::getClassTypeId());
        search.setInterest(SoSearchAction::FIRST);
        search.apply(viewer->getSceneGraph());
        SoPath* path = search.getPath();
        if (!path || path->getLength() < 2) {
            return false;
        }
        clip = static_cast<SoClipPlane*>(path->getTail());
        parent = dynamic_cast<SoGroup*>(path->getNodeFromTail(1));
        return parent != nullptr;
    }

    QPointer<Gui::View3DInventor> view;
    Gui::SoLinearDraggerContainer* arrow = nullptr;
    SoClipPlane* clip = nullptr;  // FreeCAD's, owned by the viewer
    SoGroup* parent = nullptr;
    SbVec3f base, keep, current;
};

/// Display looks (PLAN 3.8: Pretty, Gray Box, Realistic). FreeCAD's viewer draws no shadows; Coin has them
/// (SoShadowGroup: variance shadow maps, per-pixel lighting), which FreeCAD never uses. A view's objects
/// (FreeCAD's "ObjectGroup", which holds every view provider's scene) move into a shadow group with a
/// directional shadow light and a floor under them that takes their shadow; a gray material, or
/// highlights, can override theirs. FreeCAD only adds and removes the object group's children, so where it
/// sits doesn't matter to it. Destroyed, the look puts the objects back where they were.
class ViewLook
{
public:
    enum Material
    {
        Own = -1,
        Gray = 0,
        Shiny = 1
    };

    ViewLook(SoGroup* parent, SoGroup* objects)
        : parent(parent)
        , objects(objects)
    {
        parent->ref();
        objects->ref();
        shadows = new SoShadowGroup;
        shadows->ref();
        shadows->setName("StudioLook");
        shadows->quality = 1.0F;  // per-pixel lighting
        shadows->precision = 0.8F;
        shadows->intensity = 0.45F;
        shadows->smoothBorder = 0.5F;
        shadows->addChild(style(SoShadowStyle::NO_SHADOWING));
        light = new SoShadowDirectionalLight;
        light->direction.setValue(0.35F, 0.55F, -1.0F);  // from above, a little from the front left
        light->intensity = 0.35F;
        shadows->addChild(light);
        shadows->addChild(style(SoShadowStyle::CASTS_SHADOW_AND_SHADOWED));
        auto* model = new SoSeparator;  // keeps the material override off the floor
        model->renderCaching = SoSeparator::OFF;
        materials = new SoSwitch;
        materials->whichChild = SO_SWITCH_NONE;
        materials->addChild(grayMaterial());
        materials->addChild(shinyMaterial());
        model->addChild(materials);
        model->addChild(objects);
        shadows->addChild(model);
        shadows->addChild(style(SoShadowStyle::SHADOWED));
        auto* floorPart = new SoSeparator;
        auto* hints = new SoShapeHints;  // one-sided: seen from below, the model shows through
        hints->vertexOrdering = SoShapeHints::COUNTERCLOCKWISE;
        hints->shapeType = SoShapeHints::SOLID;
        floorPart->addChild(hints);
        floorColor = new SoMaterial;
        floorColor->specularColor.setValue(0.0F, 0.0F, 0.0F);
        floorPart->addChild(floorColor);
        floor = new SoCoordinate3;
        floorPart->addChild(floor);
        auto* normal = new SoNormal;
        normal->vector.setValue(0.0F, 0.0F, 1.0F);
        floorPart->addChild(normal);
        auto* binding = new SoNormalBinding;
        binding->value = SoNormalBinding::OVERALL;
        floorPart->addChild(binding);
        auto* face = new SoFaceSet;
        face->numVertices.setValue(4);
        floorPart->addChild(face);
        shadows->addChild(floorPart);

        parent->replaceChild(objects, shadows);
        sensor = new SoNodeSensor(&ViewLook::changed, this);  // the floor follows the model
        sensor->attach(objects);
        fit();
    }

    ~ViewLook()
    {
        sensor->detach();
        delete sensor;
        if (parent->findChild(shadows) >= 0) {
            parent->replaceChild(shadows, objects);
        }
        shadows->unref();
        objects->unref();
        parent->unref();
    }

    ViewLook(const ViewLook&) = delete;
    ViewLook& operator=(const ViewLook&) = delete;

    void set(Material material, const QColor& floorRgb)
    {
        materials->whichChild = material == Own ? SO_SWITCH_NONE : int(material);
        // lit by the headlight and the shadow light, the floor shows about as bright as the background
        const float dim = 0.8F;
        floorColor->diffuseColor.setValue(dim * float(floorRgb.redF()), dim * float(floorRgb.greenF()),
                                          dim * float(floorRgb.blueF()));
    }

    Material material() const
    {
        int which = materials->whichChild.getValue();
        return which == SO_SWITCH_NONE ? Own : Material(which);
    }

    /// The floor's height, or no floor (nothing to draw).
    std::optional<float> floorHeight() const
    {
        if (floor->point.getNum() == 0) {
            return std::nullopt;
        }
        return floor->point[0][2];
    }

private:
    static SoShadowStyle* style(int which)
    {
        auto* node = new SoShadowStyle;
        node->style = which;
        return node;
    }

    static SoNode* grayMaterial()
    {
        auto* group = new SoGroup;
        auto* gray = new SoMaterial;  // clay: one neutral gray, a little sheen
        gray->ambientColor.setValue(0.25F, 0.25F, 0.26F);
        gray->diffuseColor.setValue(0.62F, 0.63F, 0.65F);  // lit tops stay apart from the floor
        gray->specularColor.setValue(0.12F, 0.12F, 0.12F);
        gray->shininess = 0.2F;
        gray->emissiveColor.setIgnored(true);
        gray->transparency.setIgnored(true);
        gray->setOverride(true);
        auto* once = new SoMaterialBinding;  // not per face
        once->value = SoMaterialBinding::OVERALL;
        once->setOverride(true);
        group->addChild(gray);
        group->addChild(once);
        return group;
    }

    static SoNode* shinyMaterial()
    {
        auto* shine = new SoMaterial;  // highlights on the parts' own colors
        shine->specularColor.setValue(0.45F, 0.45F, 0.45F);
        shine->shininess = 0.55F;
        shine->ambientColor.setIgnored(true);
        shine->diffuseColor.setIgnored(true);
        shine->emissiveColor.setIgnored(true);
        shine->transparency.setIgnored(true);
        shine->setOverride(true);
        return shine;
    }

    static void changed(void* data, SoSensor* /*sensor*/)
    {
        static_cast<ViewLook*>(data)->fit();
    }

    /// The floor just under the model and well beyond it; the shadow light covers the model and its shadow.
    void fit()
    {
        SoGetBoundingBoxAction measure(SbViewportRegion(100, 100));
        measure.apply(objects);
        const SbBox3f box = measure.getBoundingBox();
        if (box.isEmpty()) {
            floor->point.setNum(0);
            return;
        }
        float dx = 0, dy = 0, dz = 0;
        box.getSize(dx, dy, dz);
        const float size = std::max({dx, dy, dz, 1e-3F});
        const SbVec3f center = box.getCenter();
        const float reach = 6.0F * size;
        const float z = box.getMin()[2] - 0.002F * size;
        const SbVec3f corners[4] = {
            SbVec3f(center[0] - reach, center[1] - reach, z),
            SbVec3f(center[0] + reach, center[1] - reach, z),
            SbVec3f(center[0] + reach, center[1] + reach, z),
            SbVec3f(center[0] - reach, center[1] + reach, z),
        };
        floor->point.setValues(0, 4, corners);
        light->bboxCenter = center;
        light->bboxSize = SbVec3f(1.6F * size, 1.6F * size, 1.6F * size);  // the shadow map is 2048 px at most
    }

    SoGroup* parent;
    SoGroup* objects;
    SoShadowGroup* shadows = nullptr;
    SoShadowDirectionalLight* light = nullptr;
    SoSwitch* materials = nullptr;
    SoMaterial* floorColor = nullptr;
    SoCoordinate3* floor = nullptr;
    SoNodeSensor* sensor = nullptr;
};

/// Over a part that can move, the view says so (PLAN 5R, polish #15; the user, 2026-12-04: "it needs to be way more
/// obvious how to move the object"): the part lights up whole, the pointer becomes an open hand, and a label by
/// it says what a drag does ("Drag to turn", "Fixed in place"). Python decides (on_hover): it hears (document,
/// assembly, path to what is under the pointer) each time FreeCAD's preselection changes, and answers (words,
/// whether it moves) or None. The cue is put up after FreeCAD has lit the face under the pointer (on the next
/// pass of the event loop), so lighting the whole part doesn't fight FreeCAD's own highlight.
///
/// A part that moves reaches a little past its edge (the user, 2026-12-05: "the selectable area to actuate the move
/// needs to increase"): with nothing that moves under the pointer, one within `reach` pixels of it gets the cue, even
/// over a part fixed in place, and a press there takes it (PartDrag).
class HoverCue: public Gui::SelectionObserver
{
public:
    /// What is under the pointer, or near it, as FreeCAD's preselection has it: the assembly, the path in it to a
    /// part's face, edge or corner, and the point.
    struct Spot
    {
        std::string document;
        std::string object;
        std::string sub;
        float x = 0;
        float y = 0;
        float z = 0;
    };

    static HoverCue& instance()
    {
        static auto* cue = new HoverCue();  // lives as long as the app
        return *cue;
    }

    /// FreeCAD's preselection, if any.
    static std::optional<Spot> preselected()
    {
        if (!Gui::Selection().hasPreselection()) {
            return std::nullopt;
        }
        const Gui::SelectionChanges& pre = Gui::Selection().getPreselection();
        Spot spot;
        spot.document = pre.pDocName ? pre.pDocName : "";
        spot.object = pre.pObjectName ? pre.pObjectName : "";
        spot.sub = pre.pSubName ? pre.pSubName : "";
        spot.x = pre.x;
        spot.y = pre.y;
        spot.z = pre.z;
        return spot;
    }

    /// Whether Python says the part at `spot` doesn't move (grounded, or held fast to a grounded part); false when
    /// there is no one to ask or it says nothing of it.
    bool saysFixed(const Spot& spot) const
    {
        if (!listener) {
            return false;
        }
        const Told told = ask(spot);
        return !told.words.empty() && !told.moves;
    }

    /// The part that moves the cue is showing for beside the pointer (not under it) in `viewer`: a press takes it.
    std::optional<Spot> nearPart(const Gui::View3DInventorViewer* viewer) const
    {
        if (!besidePart || inDrag || current() != viewer) {
            return std::nullopt;
        }
        return besidePart;
    }

    void setListener(PyObject* callable)
    {
        Base::PyGILStateLocker lock;
        Py_XDECREF(listener);
        listener = callable == Py_None ? nullptr : callable;
        Py_XINCREF(listener);
        if (!listener) {
            clear();
        }
    }

    /// The pointer moved to `at` over `widget`, `viewer`'s: the label follows it, and off a part that moves what is
    /// near it is looked at again (over one, FreeCAD's preselection says when it is left).
    void follow(Gui::View3DInventorViewer* viewer, QWidget* widget, const QPoint& at)
    {
        pointer = viewer;
        pointerAt = at;
        if (label && label->isVisible() && label->parentWidget()) {
            place(widget->mapTo(label->parentWidget(), at));
        }
        if (!moves || besidePart) {
            schedule();
        }
    }

    /// A part's drag started or ended (PartDrag): no label while dragging, a closed hand.
    void dragging(bool on)
    {
        inDrag = on;
        if (on) {
            if (label) {
                label->hide();
            }
            if (Gui::View3DInventorViewer* viewer = current()) {
                viewer->setComponentCursor(QCursor(Qt::ClosedHandCursor));
            }
        }
        else {
            schedule();
        }
    }

    void clear()
    {
        unhighlight();
        if (label) {
            label->hide();
        }
        Gui::View3DInventorViewer* viewer = current();
        if (viewer && cursorSet) {
            viewer->setComponentCursor(QCursor(Qt::ArrowCursor));
        }
        cursorSet = false;
        view = nullptr;
        words.clear();
        moves = false;
        besidePart.reset();
    }

    /// For tests: (the words shown, or "", whether the part is lit whole, the pointer's shape).
    Py::Tuple state() const
    {
        Py::Tuple result(3);
        result.setItem(0, Py::String(label && label->isVisible() ? label->text().toStdString() : std::string()));
        result.setItem(1, Py::Boolean(lit != nullptr));
        Gui::View3DInventorViewer* viewer = current();
        result.setItem(2, Py::Long(viewer ? int(viewer->getGLWidget()->cursor().shape()) : -1));
        return result;
    }

private:
    HoverCue() = default;

    /// The view the cue is in, while it is open.
    Gui::View3DInventorViewer* current() const
    {
        return view ? view->getViewer() : nullptr;
    }

    void onSelectionChanged(const Gui::SelectionChanges& msg) override
    {
        if (msg.Type == Gui::SelectionChanges::SetPreselect || msg.Type == Gui::SelectionChanges::RmvPreselect) {
            schedule();
        }
    }

    void schedule()
    {
        if (!pending) {
            pending = true;
            QTimer::singleShot(0, [] {
                HoverCue& cue = instance();
                cue.pending = false;
                cue.update();
            });
        }
    }

    /// What Python said of a spot: the words, and whether the part moves.
    struct Told
    {
        std::string words;
        bool moves = false;
    };

    Told ask(const Spot& spot) const
    {
        Told told;
        Base::PyGILStateLocker lock;
        try {
            Py::Callable asked(listener);
            Py::Tuple args(3);
            args.setItem(0, Py::String(spot.document));
            args.setItem(1, Py::String(spot.object));
            args.setItem(2, Py::String(spot.sub));
            Py::Object answer = asked.apply(args);
            if (!answer.isNone()) {
                Py::Sequence said(answer);
                told.words = Py::String(said[0]).as_std_string("utf-8");
                told.moves = Py::Boolean(said[1]);
            }
        }
        catch (Py::Exception&) {
            Base::PyException error;
            error.reportException();
        }
        return told;
    }

    void update()
    {
        if (inDrag) {
            return;
        }
        if (!listener) {
            clear();
            return;
        }
        std::optional<Spot> spot = preselected();
        Told told = spot ? ask(*spot) : Told();
        bool beside = false;
        if (!told.moves) {  // nothing that moves under the pointer: one just beside it?
            if (auto found = nearby()) {
                spot = found->first;
                told = found->second;
                beside = true;
            }
        }
        App::Document* doc = spot ? App::GetApplication().getDocument(spot->document.c_str()) : nullptr;
        App::DocumentObject* made = doc ? doc->getObject(spot->object.c_str()) : nullptr;
        Gui::Document* gui = doc ? Gui::Application::Instance->getDocument(doc) : nullptr;
        auto* view = gui ? dynamic_cast<Gui::View3DInventor*>(gui->getActiveView()) : nullptr;
        if (told.words.empty() || !made || !view) {
            clear();
            return;
        }
        const std::string part = spot->sub.substr(0, spot->sub.find('.') + 1);  // "Body001." of "Body001.Shape.Face6"
        if (this->view && this->view != view) {
            clear();
        }
        this->view = view;
        Gui::View3DInventorViewer* viewer = view->getViewer();
        if (told.moves) {  // again each time: FreeCAD's own highlight going off a face takes the part's off too
            highlight(made, part);
        }
        else {
            unhighlight();
        }
        viewer->setComponentCursor(QCursor(told.moves ? Qt::OpenHandCursor : Qt::ArrowCursor));
        cursorSet = true;
        words = told.words;
        moves = told.moves;
        besidePart = beside ? spot : std::nullopt;
        show(view);
    }

    /// A part that moves within `reach` pixels of the pointer, and what Python said of it, when none is under it.
    /// Rays around the pointer, nearer ones first (FreeCAD's own pick reaches past only lines and points, not faces).
    std::optional<std::pair<Spot, Told>> nearby() const
    {
        Gui::View3DInventorViewer* viewer = pointer;
        if (!viewer || viewer->isEditing() || !viewer->isSelectionEnabled()) {
            return std::nullopt;
        }
        Gui::Document* gui = viewer->getDocument();
        QWidget* widget = viewer->getGLWidget();
        if (!gui || !widget->rect().contains(pointerAt)
            || gui->getDocument()->countObjectsOfType("Assembly::AssemblyObject") == 0) {  // no parts to drag: no rays
            return std::nullopt;
        }
        const double ratio = widget->devicePixelRatioF();
        const double turn = 2 * std::acos(-1.0);
        std::set<std::string> asked;
        for (const double distance : {reach / 2.0, double(reach)}) {
            for (int k = 0; k < 8; ++k) {
                const double x = pointerAt.x() + distance * std::cos(turn * k / 8);
                const double y = pointerAt.y() + distance * std::sin(turn * k / 8);
                SoRayPickAction pick(viewer->getSoRenderManager()->getViewportRegion());
                pick.setPoint(SbVec2s(short(std::lround(x * ratio)),  // the view's own pixels, from its bottom
                                      short(std::lround((widget->height() - y - 1.0) * ratio))));
                pick.apply(viewer->getSoRenderManager()->getSceneGraph());
                const SoPickedPoint* picked = pick.getPickedPoint();
                Gui::ViewProviderDocumentObject* vp =
                    picked ? gui->getViewProviderByPathFromHead(picked->getPath()) : nullptr;
                std::string sub;
                if (!vp || !vp->getObject() || !vp->getElementPicked(picked, sub) || sub.empty()) {
                    continue;
                }
                Spot spot;
                spot.document = gui->getDocument()->getName();
                spot.object = vp->getObject()->getNameInDocument();
                spot.sub = sub;
                const SbVec3f& point = picked->getPoint();
                spot.x = point[0];
                spot.y = point[1];
                spot.z = point[2];
                if (!asked.insert(spot.object + "." + sub.substr(0, sub.find('.') + 1)).second) {
                    continue;  // that part asked about already
                }
                Told told = ask(spot);
                if (told.moves) {
                    return std::make_pair(spot, told);
                }
            }
        }
        return std::nullopt;
    }

    void show(Gui::View3DInventor* view)
    {
        if (!label || label->parentWidget() != view) {
            delete label;
            label = new QLabel(view);
            label->setObjectName(QStringLiteral("StudioHoverCue"));
            label->setAttribute(Qt::WA_TransparentForMouseEvents);
            label->setStyleSheet(QStringLiteral(
                "QLabel#StudioHoverCue { background: rgba(28, 28, 30, 225); color: white; border-radius: 4px;"
                " padding: 3px 8px; font-size: 12px; }"
            ));
        }
        label->setText(QString::fromStdString(words));
        label->adjustSize();
        place(view->mapFromGlobal(QCursor::pos()));
        label->show();
        label->raise();
    }

    void place(const QPoint& at)
    {
        QWidget* parent = label->parentWidget();
        int x = at.x() + 16;
        int y = at.y() + 20;
        x = std::min(x, parent->width() - label->width() - 4);
        y = std::min(y, parent->height() - label->height() - 4);
        label->move(std::max(x, 0), std::max(y, 0));
    }

    void highlight(App::DocumentObject* made, const std::string& part)
    {
        unhighlight();
        auto* vp = dynamic_cast<Gui::ViewProviderDocumentObject*>(Gui::Application::Instance->getViewProvider(made));
        if (!vp || part.empty()) {
            return;
        }
        SoDetail* detail = nullptr;
        auto* path = static_cast<SoFullPath*>(new SoPath(10));
        path->ref();
        if (!vp->getDetailPath(part.c_str(), path, true, detail) || !path->getLength()) {
            delete detail;
            path->unref();
            return;
        }
        delete detail;
        const unsigned long packed = App::GetApplication()
                                         .GetParameterGroupByPath("User parameter:BaseApp/Preferences/View")
                                         ->GetUnsigned("HighlightColor", 0xe1e114ff);
        SbColor color;
        color.setValue(float((packed >> 24) & 0xff) / 255.F, float((packed >> 16) & 0xff) / 255.F,
                       float((packed >> 8) & 0xff) / 255.F);
        Gui::SoHighlightElementAction action;
        action.setHighlighted(true);
        action.setColor(color);
        action.setElement(nullptr);  // the whole part
        action.apply(path);
        lit = path;
    }

    void unhighlight()
    {
        if (lit) {
            if (view) {  // a closed design's view is gone, its nodes with it
                Gui::SoHighlightElementAction off;
                off.apply(lit);
            }
            lit->unref();
            lit = nullptr;
        }
    }

    static constexpr int reach = 12;  // pixels past a part that moves where it can still be taken

    PyObject* listener = nullptr;
    QPointer<QLabel> label;
    QPointer<Gui::View3DInventor> view;
    QPointer<Gui::View3DInventorViewer> pointer;  // the view the pointer is over, and where (its widget's pixels)
    QPoint pointerAt;
    std::optional<Spot> besidePart;  // the part the cue is for, when beside the pointer ("near" is a Windows macro)
    SoFullPath* lit = nullptr;
    std::string words;
    bool moves = false;
    bool cursorSet = false;
    bool pending = false;
    bool inDrag = false;
};

/// Parts dragged in the view as their joints allow, without an assembly mode (PLAN 5.5, docs/adr/0023).
/// FreeCAD's assembly drags its parts with the solver live (a part on a revolute joint turns, on a slider
/// slides, a free one follows the pointer, grounded ones stay; one undo step), but only in its assembly mode,
/// where FreeCAD's viewer passes the mouse to the assembly's view provider. Studio passes it outside that mode
/// (FreeCAD's drag runs there too, moving only the part under the pointer: docs/CORE_PATCHES.md): a left press
/// on a part of the design's assembly, once the pointer has moved a few pixels (a click still only picks),
/// then the pointer's moves and the release. Nothing is passed while a tool or an edit is open, or with Ctrl,
/// Shift or another button held (FreeCAD's picking and orbiting).
class PartDrag
{
public:
    /// Watches `viewer`'s mouse, once; whether it wasn't watched yet.
    static bool install(Gui::View3DInventorViewer* viewer)
    {
        if (viewer->property(marker).toBool()) {
            return false;
        }
        viewer->setProperty(marker, true);
        viewer->addEventCallback(SoEvent::getClassTypeId(), &PartDrag::event, nullptr);
        QWidget* widget = viewer->getGLWidget();
        widget->installEventFilter(new ReleaseWatch(widget, viewer));
        return true;
    }

private:
    /// FreeCAD's picking takes a click's release before the view's event callbacks hear it, so a part only
    /// clicked stayed grabbed and followed the pointer, no button held. The left button's release is watched
    /// on the view's widget too, where it comes first: a grab that didn't become a drag ends there.
    class ReleaseWatch: public QObject
    {
    public:
        ReleaseWatch(QWidget* widget, Gui::View3DInventorViewer* viewer)
            : QObject(widget)
            , viewer(viewer)
        {}

        bool eventFilter(QObject* watched, QEvent* event) override
        {
            if (event->type() == QEvent::MouseButtonRelease
                && static_cast<QMouseEvent*>(event)->button() == Qt::LeftButton && grab && !grab->dragging) {
                grab.reset();
            }
            else if (event->type() == QEvent::MouseMove && viewer) {  // the hover cue follows the pointer
                HoverCue::instance().follow(viewer, static_cast<QWidget*>(watched),
                                            static_cast<QMouseEvent*>(event)->position().toPoint());
            }
            else if (event->type() == QEvent::Leave) {
                HoverCue::instance().clear();
            }
            return QObject::eventFilter(watched, event);
        }

    private:
        QPointer<Gui::View3DInventorViewer> viewer;
    };

    /// A left press on a part, until it is let go.
    struct Grab
    {
        Gui::View3DInventorViewer* viewer = nullptr;
        SbVec2s at;
        std::string document;
        std::string assembly;  // what was under the pointer (FreeCAD's preselection): the assembly, and the
        std::string sub;       // path in it to the part's face, edge or corner
        float x = 0;
        float y = 0;
        float z = 0;
        bool dragging = false;
    };

    static void event(void* /*data*/, SoEventCallback* node)
    {
        auto* viewer = static_cast<Gui::View3DInventorViewer*>(node->getUserData());
        const SoEvent* ev = node->getEvent();
        try {
            if (ev->isOfType(SoMouseButtonEvent::getClassTypeId())) {
                if (SoMouseButtonEvent::isButtonPressEvent(ev, SoMouseButtonEvent::BUTTON1)) {
                    finish(ev->getPosition());  // a release never heard
                    grab = pressed(viewer, ev);
                }
                else if (SoMouseButtonEvent::isButtonReleaseEvent(ev, SoMouseButtonEvent::BUTTON1)) {
                    if (grab && grab->viewer == viewer && finish(ev->getPosition())) {
                        node->setHandled();
                    }
                    grab.reset();
                }
                else if (grab && !grab->dragging) {
                    grab.reset();  // another button: FreeCAD's navigation (orbiting is middle and left)
                }
            }
            else if (ev->isOfType(SoLocation2Event::getClassTypeId()) && grab && grab->viewer == viewer) {
                if (moved(ev->getPosition())) {
                    node->setHandled();
                }
            }
        }
        catch (const Base::Exception& error) {
            grab.reset();
            error.reportException();
        }
        catch (...) {
            grab.reset();
            Base::Console().error("Studio: a part's drag failed\n");
        }
    }

    static std::optional<Grab> pressed(Gui::View3DInventorViewer* viewer, const SoEvent* ev)
    {
        constexpr auto otherButtons = Qt::MiddleButton | Qt::RightButton;
        if (ev->wasCtrlDown() || ev->wasShiftDown() || (QApplication::mouseButtons() & otherButtons).toInt() != 0
            || viewer->isEditing() || viewer->isSelecting() || !viewer->isSelectionEnabled()
            || Gui::Control().activeDialog()) {
            return std::nullopt;
        }
        Gui::Document* gui = viewer->getDocument();
        // a part that moves just beside the pointer (its cue showing) before a fixed one under it
        std::optional<HoverCue::Spot> pre = HoverCue::instance().nearPart(viewer);
        if (!pre) {
            pre = HoverCue::preselected();
            // a part that says "Fixed in place" isn't grabbed: FreeCAD's drag was asked only once the drag had
            // started, and took a part held fast through another (an arm clamped by a nut) after a swing taken
            // back, solving it 0.2 mm off as an undo step that Ctrl+Z then took instead of the nut (2026-12-06)
            if (pre && HoverCue::instance().saysFixed(*pre)) {
                return std::nullopt;
            }
        }
        if (!gui || !pre || pre->document != gui->getDocument()->getName()) {
            return std::nullopt;
        }
        App::DocumentObject* root = gui->getDocument()->getObject(pre->object.c_str());
        if (!root || !root->isDerivedFrom(Base::Type::fromName("Assembly::AssemblyObject"))) {
            return std::nullopt;  // not a part of the design's assembly
        }
        Grab made;
        made.viewer = viewer;
        made.at = ev->getPosition();
        made.document = pre->document;
        made.assembly = pre->object;
        made.sub = pre->sub;
        made.x = pre->x;
        made.y = pre->y;
        made.z = pre->z;
        return made;
    }

    /// The pointer moved with the part grabbed: the drag started once it is far enough, then followed.
    /// Whether FreeCAD's drag has the move.
    static bool moved(const SbVec2s& at)
    {
        Gui::ViewProvider* assembly = assemblyView();
        if (!assembly) {
            grab.reset();
            return false;
        }
        Gui::View3DInventorViewer* viewer = grab->viewer;
        if (!grab->dragging) {
            // in the view's own pixels, as FreeCAD's box selection measures it (NavigationStyle::
            // selectionMoveThreshold), which hears of the move after this: the drag starts first. Scaled to the
            // screen it started later on any screen above 100 %, and a slow drag became a box (the user's 125 %
            // screen, 2026-12-05)
            const double reach = QApplication::startDragDistance();
            const double dx = at[0] - grab->at[0];
            const double dy = at[1] - grab->at[1];
            if (dx * dx + dy * dy < reach * reach) {
                return false;
            }
            // FreeCAD's drag takes the part under the pointer when it starts: the one grabbed, not what the
            // pointer has come over since
            Gui::Selection().rmvPreselect();
            Gui::Selection().setPreselect(
                grab->document.c_str(),
                grab->assembly.c_str(),
                grab->sub.c_str(),
                grab->x,
                grab->y,
                grab->z,
                Gui::SelectionChanges::MsgSource::Internal
            );
            const bool picking = viewer->isSelectionEnabled();
            tell("start", *grab);
            assembly->mouseButtonPressed(1, true, grab->at, viewer);
            assembly->mouseMove(grab->at, viewer);  // the drag starts where the part was grabbed
            if (!picking || viewer->isSelectionEnabled()) {  // FreeCAD's drag turns picking off while it runs
                grab.reset();  // nothing to move there (a grounded part)
                return false;
            }
            grab->dragging = true;
        }
        assembly->mouseMove(at, viewer);
        if (grab) {
            tell("step", *grab);
        }
        return true;
    }

    /// The drag ended at `at`, if one was running; whether one was.
    static bool finish(const SbVec2s& at)
    {
        if (!grab || !grab->dragging) {
            return false;
        }
        Gui::ViewProvider* assembly = assemblyView();
        Gui::View3DInventorViewer* viewer = grab->viewer;
        const Grab done = *grab;
        grab.reset();
        if (assembly) {
            assembly->mouseButtonPressed(1, false, at, viewer);  // FreeCAD's endMove: its undo step closed
        }
        tell("end", done);
        return true;
    }

    /// Python told of each drag (snap together, PLAN 5.9; parts stopped at contact, 5.10): ("start", "step" or
    /// "end", document, assembly, the path to what was grabbed in it). "start" comes before FreeCAD's drag moves
    /// anything, "step" after each move it makes.
    static void tell(const char* kind, const Grab& done)
    {
        if (std::string(kind) != "step") {
            HoverCue::instance().dragging(std::string(kind) == "start");
        }
        if (!listener) {
            return;
        }
        Base::PyGILStateLocker lock;
        try {
            Py::Callable told(listener);
            Py::Tuple args(4);
            args.setItem(0, Py::String(kind));
            args.setItem(1, Py::String(done.document));
            args.setItem(2, Py::String(done.assembly));
            args.setItem(3, Py::String(done.sub));
            told.apply(args);
        }
        catch (Py::Exception&) {
            Base::PyException error;
            error.reportException();
        }
    }

public:
    /// What hears of each drag (None: nothing).
    static void setListener(PyObject* callable)
    {
        Base::PyGILStateLocker lock;
        Py_XDECREF(listener);
        listener = callable == Py_None ? nullptr : callable;
        Py_XINCREF(listener);
    }

private:

    static Gui::ViewProvider* assemblyView()
    {
        App::Document* doc = App::GetApplication().getDocument(grab->document.c_str());
        App::DocumentObject* made = doc ? doc->getObject(grab->assembly.c_str()) : nullptr;
        return made ? Gui::Application::Instance->getViewProvider(made) : nullptr;
    }

    static constexpr const char* marker = "StudioPartDrag";
    static inline std::optional<Grab> grab;
    static inline PyObject* listener = nullptr;
};

/// Construction on and off while sketching (PLAN 3.13; Fusion's X). It runs FreeCAD's
/// Sketcher_ToggleConstruction: with sketch geometry selected that switches the geometry to or from
/// construction, otherwise it switches what gets drawn next. Python can't read whether construction
/// is on, so this command is a C++ one: FreeCAD tells the commands registered for its
/// "ToggleConstruction" mode whenever construction goes on or off (the toggle, another sketch edited,
/// editing ends), and this one keeps that for Studio's toolbar and tells it (watch_construction).
class ConstructionCommand: public Gui::Command
{
public:
    ConstructionCommand()
        : Command("Studio_Construction")
    {
        sAppModule = "Studio";
        sGroup = "Studio";
        sMenuText = QT_TR_NOOP("Construction");
        sToolTipText = QT_TR_NOOP(
            "Draws construction geometry from now on, or turns the selected sketch geometry into "
            "construction geometry and back"
        );
        sWhatsThis = "Studio_Construction";
        sStatusTip = sToolTipText;
        sPixmap = "Sketcher_ToggleConstruction";
        eType = ForEdit | NoTransaction;  // FreeCAD's toggle opens its own undo step
    }

    const char* className() const override
    {
        return "StudioGui::ConstructionCommand";
    }

    bool isActive() override
    {
        Gui::Command* toggle = Gui::Application::Instance->commandManager().getCommandByName(
            "Sketcher_ToggleConstruction"
        );
        return toggle && toggle->isActive();
    }

    /// mode: FreeCAD's SketcherGui::GeometryCreationMode (0 normal, 1 construction).
    void updateAction(int mode) override
    {
        on = mode == 1;
        if (Gui::Action* action = getAction()) {
            action->setCheckable(true);
            action->setChecked(on);
        }
        if (!listener) {
            return;
        }
        Base::PyGILStateLocker lock;
        try {
            Py::Callable(listener).apply(Py::Tuple());
        }
        catch (Py::Exception&) {
            Base::PyException error;  // takes the pending Python error
            error.reportException();
        }
    }

    static inline bool on = false;
    static inline PyObject* listener = nullptr;  // a new reference while set

protected:
    void activated(int) override
    {
        Gui::Application::Instance->commandManager().runCommandByName("Sketcher_ToggleConstruction");
    }
};

class Module: public Py::ExtensionModule<Module>
{
public:
    Module()
        : Py::ExtensionModule<Module>("StudioGui")
    {
        add_varargs_method(
            "initialize_workbench",
            &Module::initializeWorkbench,
            "initialize_workbench(name) -> bool\n\n"
            "Makes a workbench's commands exist without switching to it: does what FreeCAD's\n"
            "first activation does before activating (Gui::Application::activateWorkbench).\n"
            "For a Python workbench it creates the C++ workbench object and attaches it as\n"
            "__Workbench__ (Initialize() needs it); then it runs Initialize(); for a C++ workbench\n"
            "it then creates the workbench object. A later activateWorkbench() sees __Workbench__\n"
            "and skips both, so nothing runs twice. Returns False if the workbench was already\n"
            "initialized."
        );
        add_varargs_method(
            "add_commands",
            &Module::addCommands,
            "add_commands()\n\n"
            "Registers Studio's C++ commands (once): Studio_Construction (PLAN 3.13)."
        );
        add_varargs_method(
            "construction_mode",
            &Module::constructionMode,
            "construction_mode() -> bool\n\n"
            "Whether the sketch being edited draws construction geometry (Studio_Construction)."
        );
        add_varargs_method(
            "watch_construction",
            &Module::watchConstruction,
            "watch_construction(callback)\n\n"
            "callback() whenever construction goes on or off; None stops."
        );
        add_varargs_method(
            "add_key_filter",
            &Module::addKeyFilter,
            "add_key_filter(callback) -> int\n\n"
            "Installs an application-wide key filter (docs/adr/0008). callback(event_type, key,\n"
            "modifiers) -> bool is called only for ShortcutOverride and KeyPress events of main-window\n"
            "widgets that aren't text fields, while no modal dialog is open; True claims the key.\n"
            "Returns an id for remove_key_filter()."
        );
        add_varargs_method(
            "remove_key_filter",
            &Module::removeKeyFilter,
            "remove_key_filter(id): removes a filter installed by add_key_filter()."
        );
        add_varargs_method(
            "watch_mouse_release",
            &Module::watchMouseRelease,
            "watch_mouse_release(callback) -> int\n\n"
            "callback() once the left mouse button has been let go in the main window and the release\n"
            "handled (a drag arrow's drag has finished by then); once per release. Returns an id for\n"
            "unwatch_mouse_release()."
        );
        add_varargs_method(
            "unwatch_mouse_release",
            &Module::unwatchMouseRelease,
            "unwatch_mouse_release(id): stops a watch_mouse_release()."
        );
        add_varargs_method(
            "section",
            &Module::section,
            "section(px, py, pz, nx, ny, nz, size) -> bool\n\n"
            "Cuts the active 3D view with the plane through (px, py, pz) keeping the side the normal\n"
            "(nx, ny, nz) points to, and puts Extrude's arrow on it to drag it (PLAN 3.7); `size` (mm,\n"
            "the model's) sizes the arrow. Replaces a section already on. False without a 3D view."
        );
        add_varargs_method(
            "set_look",
            &Module::setLook,
            "set_look(shadows, gray, shiny, floor_color)\n\n"
            "Studio's look on every open 3D view, and on views opened later when called again (PLAN 3.8):\n"
            "shadows on a floor under the model (floor_color \"#RRGGBB\"), every part in one gray, or\n"
            "highlights on the parts' own colors. All false takes it off."
        );
        add_varargs_method(
            "look",
            &Module::look,
            "look() -> (shadows, gray, shiny, floor height or None)\n\n"
            "For tests: Studio's look on the active 3D view (set_look)."
        );
        add_varargs_method(
            "draw_style",
            &Module::drawStyle,
            "draw_style() -> str or None\n\n"
            "How the active 3D view draws the model: FreeCAD's draw style (\"As Is\", \"Shaded\",\n"
            "\"Hidden Line\", \"Wireframe\"…), which its Python API can set but not read (PLAN 3.8)."
        );
        add_varargs_method(
            "section_off",
            &Module::sectionOff,
            "section_off(): ends the section view."
        );
        add_varargs_method(
            "section_plane",
            &Module::sectionPlane,
            "section_plane() -> ((px, py, pz), (nx, ny, nz)) or None\n\n"
            "Where the section plane is now (dragged or not) and the side it keeps; None while off\n"
            "(also once its view closed)."
        );
        add_varargs_method(
            "section_drag",
            &Module::sectionDrag,
            "section_drag(distance)\n\n"
            "For tests: moves the section as dragging its arrow by `distance` mm along itself would\n"
            "(negative: back into what is kept)."
        );
        add_varargs_method(
            "add_field_menu",
            &Module::addFieldMenu,
            "add_field_menu(items, chosen)\n\n"
            "Right-clicking a size box in the task panel shows FreeCAD's items (recent values, Save Value,\n"
            "Edit) and then Studio's: items(field, value) -> labels for that box (none: FreeCAD's own\n"
            "menu); chosen(field, label, value) when one is picked. `field` is the box's object name,\n"
            "values in its unit's base (mm, degrees). Replaces an earlier pair (PLAN 3.6)."
        );
        add_varargs_method(
            "right_click_field",
            &Module::rightClickField,
            "right_click_field(object_name)\n\n"
            "For tests: right-clicks the middle of the visible size box with that object name (the event\n"
            "is posted, as the window system's are). KeyError if none shows."
        );
        add_varargs_method(
            "choose_popup",
            &Module::choosePopup,
            "choose_popup(label) -> bool\n\n"
            "For tests: picks the item with that text (without '&') in the menu open now, as a click\n"
            "would (an item showing its key after a tab matches by its name too). False if no menu is open\n"
            "or it has no such enabled item."
        );
        add_varargs_method(
            "declared_shortcut",
            &Module::declaredShortcut,
            "declared_shortcut(name) -> str\n\n"
            "The key sequence a command declares as its default (Command::getAccel), whether or not\n"
            "a menu or toolbar shows the command; '' if it declares none. FreeCAD's own Python API\n"
            "reports a command's shortcut only through its button. KeyError for an unknown command."
        );
        add_varargs_method(
            "add_icons",
            &Module::addIcons,
            "add_icons({svg_path: [icon names]}) -> int\n\n"
            "Puts each drawing into FreeCAD's icon cache under each of the names, replacing what is\n"
            "cached (docs/adr/0010): FreeCAD's commands, menus and model tree look icons up there by\n"
            "name first. Each SVG is drawn once, at 32 px (times the screen scale). Returns the number of drawings added."
        );
        add_varargs_method(
            "style_panels",
            &Module::stylePanels,
            "style_panels(group_background, group_text, icon_color, status_text)\n\n"
            "Styles FreeCAD's panels where Qt's palette doesn't reach (docs/adr/0010): the property\n"
            "editors' group rows, their tab box drawn flat, the panel title buttons' icons tinted, the\n"
            "status bar's text color (set again, which re-polishes its labels after a mode switch).\n"
            "Colors are '#RRGGBB'. In C++ because Python wrappers of some of these widgets (FreeCAD's\n"
            "model tree, its panel manager's) make FreeCAD abort when it exits (docs/BASELINE.md)."
        );
        add_varargs_method(
            "panel_style",
            &Module::panelStyle,
            "panel_style() -> dict\n\n"
            "What style_panels set, read back for checks: 'group_rows' [(background, text)] per\n"
            "property editor, 'flat_property_area' [bool], 'title_icons' {action name: PNG bytes},\n"
            "'status_labels' [(name, text color)] for the status bar's plain labels, 'views'\n"
            "[(class name, paints its background)] for the model trees and property editors.\n"
            "Colors '#RRGGBB'."
        );
        add_varargs_method(
            "units_changed",
            &Module::unitsChanged,
            "units_changed()\n\n"
            "Shows sizes in the unit schema just set (PLAN 3.1), as FreeCAD's own unit menu in the status\n"
            "bar does: updates the documents' views and repaints the property editors, whose rows format\n"
            "their sizes when drawn. In C++ for the same reason as style_panels."
        );
        add_varargs_method(
            "install_size_box_typing",
            &Module::installSizeBoxTyping,
            "install_size_box_typing()\n\n"
            "From now on, typing into a size box (the boxes sketch tools show while drawing, a task\n"
            "panel's lengths) replaces its whole text, unit included, as in Fusion (PLAN 3.2, 3.5).\n"
            "Once per session."
        );
        add_varargs_method(
            "on_drag",
            &Module::onDrag,
            "on_drag(callable)\n\n"
            "Calls callable(kind, document, assembly, sub) as parts are dragged (PLAN 5.9, 5.10): kind is\n"
            "'start' (before anything moves), 'step' (after each move) or 'end'; sub is the path in the\n"
            "assembly to what was grabbed. None stops it."
        );
        add_varargs_method(
            "on_hover",
            &Module::onHover,
            "on_hover(callable)\n\n"
            "Over a part, the view says what a drag does (PLAN 5R): callable(document, assembly, sub) is\n"
            "called as what is under the pointer changes, and answers (words, moves) or None. A part that\n"
            "moves is lit whole and gets an open hand; the words show by the pointer. None stops it."
        );
        add_varargs_method(
            "hover_cue",
            &Module::hoverCue,
            "hover_cue() -> (words, lit, cursor)\n\n"
            "For tests: the hover cue's words shown ('' for none), whether a part is lit whole, and the\n"
            "view's pointer shape (Qt's number; -1 without a cue)."
        );
        add_varargs_method(
            "view_global",
            &Module::viewGlobal,
            "view_global(x, y, z) -> (gx, gy)\n\n"
            "Where a point (document coordinates, mm) shows in the active 3D view, on the screen."
        );
        add_varargs_method(
            "view_frame",
            &Module::viewFrame,
            "view_frame() -> (gx, gy, width, height)\n\n"
            "The active 3D view's place on the screen."
        );
        add_varargs_method(
            "view_point",
            &Module::viewPoint,
            "view_point(x, y, z) -> (px, py)\n\n"
            "For tests: where a point (document coordinates, mm) shows in the active 3D view, in the view\n"
            "widget's pixels from its top left."
        );
        add_varargs_method(
            "recovery_file_due",
            &Module::recoveryFileDue,
            "recovery_file_due(document) -> whether FreeCAD's auto-saver was there to ask\n\n"
            "For tests: as when the auto-saver's timer comes round for the document (by its name)."
        );
        add_varargs_method(
            "view_size",
            &Module::viewSize,
            "view_size() -> (width, height)\n\n"
            "For tests: the active 3D view widget's size in pixels."
        );
        add_varargs_method(
            "view_mouse",
            &Module::viewMouse,
            "view_mouse(action, px, py)\n\n"
            "For tests: 'move', 'press', 'release' or 'click' (left button), or 'right_click', at a pixel\n"
            "of the active 3D view."
        );
        add_varargs_method(
            "view_picking",
            &Module::viewPicking,
            "view_picking(on) -> bool\n\n"
            "Turns picking (selecting, and its highlight under the cursor) off in the active 3D view, or back\n"
            "on as it was in the view it was turned off in, as FreeCAD's sketcher does while it draws\n"
            "(View3DInventorViewer::setSelectionEnabled): for a tool taking the view's clicks itself (the 3D\n"
            "spline's, PLAN 4.5). FreeCAD's selection takes a click before the view's event callbacks hear it.\n"
            "False without a 3D view, or on with nothing turned off."
        );
        add_varargs_method(
            "popup_menu",
            &Module::popupMenu,
            "popup_menu() -> list of str or None\n\n"
            "For tests: the items of the menu open now (a right-click menu), without the '&' of their\n"
            "shortcut letters; None if no menu is open."
        );
        add_varargs_method(
            "close_popups",
            &Module::closePopups,
            "close_popups() -> int\n\n"
            "For tests: closes every open menu, as clicking elsewhere would. Returns how many it closed."
        );
        add_varargs_method(
            "type_keys",
            &Module::typeKeys,
            "type_keys(text)\n\n"
            "For tests: types `text` into the main window's focus widget; keys by name in braces: {Tab},\n"
            "{Return}, {Escape}, {Backspace}, {Delete}, {F2}. Raises RuntimeError if nothing has the focus."
        );
        add_varargs_method(
            "focus_field",
            &Module::focusField,
            "focus_field(object_name)\n\n"
            "For tests: focuses the main window's visible field with that object name, as FreeCAD does\n"
            "when it opens a task (a size field gets its number selected). Raises KeyError if none."
        );
        add_varargs_method(
            "commit_typing",
            &Module::commitTyping,
            "commit_typing() -> bool\n\n"
            "The box being typed in lets go of the keyboard, as when the user clicks the panel's OK: it takes\n"
            "what was typed (a size box keeps typing pending until then). Finish on Studio's toolbar doesn't\n"
            "take the keyboard, so it calls this before closing the panel. True if a box let go."
        );
        add_varargs_method(
            "field_text",
            &Module::fieldText,
            "field_text(object_name) -> str or None\n\n"
            "For tests: the text the main window's visible field with that object name shows."
        );
        add_varargs_method(
            "wheel_field",
            &Module::wheelField,
            "wheel_field(object_name, notches) -> bool\n\n"
            "For tests: turns the mouse wheel over the main window's visible size box with that object name,\n"
            "`notches` notches (up for more, negative for down). False if no such box shows."
        );
        add_varargs_method(
            "on_console",
            &Module::onConsole,
            "on_console(callback)\n\n"
            "callback(kind, source, text) for each warning and error FreeCAD's console gets ('warning', 'error',\n"
            "'critical'), on the main thread after the message: the journal's (studio.shell.journal). Kept for the\n"
            "life of the app; a second call replaces the callback."
        );
        add_varargs_method(
            "restyle_extrude",
            &Module::restyleExtrudeMethod,
            "restyle_extrude(output, can_switch, icons, layout) -> bool\n\n"
            "Reorganizes the open panel `layout` describes (studio.viewmodels.feature_layouts: Extrude, Cut,\n"
            "Revolve, Revolve Cut) as Inventor's (Direction, its rows, Output, More) and shows its toolbar in\n"
            "the 3D view. `output`: 'join', 'cut' or 'intersect', what the feature does now; `can_switch` False\n"
            "turns off the outputs that would replace it (an existing feature edited); `icons`: {name: SVG\n"
            "file}. FreeCAD's panel keeps doing the work. False if no such panel is open."
        );
        add_varargs_method(
            "on_extrude_output",
            &Module::onExtrudeOutput,
            "on_extrude_output(callback)\n\n"
            "callback('join' | 'cut' | 'intersect') when the user picks another output in the Extrude or Cut\n"
            "panel or its toolbar. Kept for the life of the app."
        );
        add_varargs_method(
            "click_widget",
            &Module::clickWidget,
            "click_widget(object_name) -> bool\n\n"
            "For tests: clicks the middle of the main window's visible widget with that object name, a real\n"
            "press and release. False if none shows."
        );
        add_varargs_method(
            "click_into",
            &Module::clickInto,
            "click_into(object_name) -> bool\n\n"
            "For tests: a click in the main window's visible box with that object name, as the user's: it takes\n"
            "the keys (Qt gives the focus only for the window system's own presses) and the press lands on its\n"
            "text, right of the middle. False if none shows."
        );
        add_varargs_method(
            "click_cell",
            &Module::clickCell,
            "click_cell(object_name, row, column) -> bool\n\n"
            "For tests: a click in the middle of that cell (counted from 0) of the main window's visible table or\n"
            "list with that object name, as the user's: it takes the keys. False if none shows or no such cell."
        );
        add_varargs_method(
            "click_tab",
            &Module::clickTab,
            "click_tab(text) -> bool\n\n"
            "For tests: a click on the first tab of the main window's visible tab bars whose text starts with\n"
            "`text` (a document's 3D view, a spreadsheet). False if none."
        );
        add_varargs_method(
            "click_item",
            &Module::clickItem,
            "click_item(object_name, text) -> str or None\n\n"
            "For tests: a click on the first item whose text starts with `text` in a visible list or tree, the\n"
            "main window's widget with that object name or one inside it (a tree's branches opened to it, as\n"
            "the user would): it takes the keys. The item's whole text, or None if there is none."
        );
        add_varargs_method(
            "widget_state",
            &Module::widgetState,
            "widget_state(object_name) -> dict or None\n\n"
            "{'visible', 'enabled', 'checked', 'text', 'index' (a list's item, else -1), 'icon_colored' (its\n"
            "icon, a button's or a list item's, in colors as FreeCAD's are, not Studio's gray), 'rect': (x, y,\n"
            "width, height) in the main window} of the main window's widget with that object name (a visible\n"
            "one first); None if none."
        );
        add_varargs_method(
            "contact_hit",
            &Module::contactHit,
            "contact_hit(key_a, shape_a, placement_a, key_b, shape_b, placement_b) -> bool\n\n"
            "Whether part a (its shape in its own frame, at placement_a) runs into part b, by their meshes: each\n"
            "shape meshed once and kept by its key (a new key for a changed shape); a's mesh shrunk inward by\n"
            "0.05 mm, so faces that only touch don't count. A drag's contact check (stop_at_contact)."
        );
        add_varargs_method(
            "input_hints",
            &Module::inputHints,
            "input_hints() -> str\n\n"
            "For tests: the text of the hints the tool going on gives in the status bar (\"set rotation angle\"),\n"
            "its key and mouse pictures left out; \"\" if none."
        );
        add_varargs_method(
            "set_choice",
            &Module::setChoice,
            "set_choice(object_name, index) -> bool\n\n"
            "Picks item `index` of the main window's visible list (QComboBox) with that object name, as the\n"
            "user would (its panel follows). False if none shows."
        );
        add_varargs_method(
            "set_checked",
            &Module::setChecked,
            "set_checked(object_name, checked) -> bool\n\n"
            "Ticks or clears the main window's check box (or checkable button) with that object name, shown\n"
            "or kept hidden by Studio, as a click would; its panel follows. False if there is none."
        );
        add_varargs_method(
            "install_inch_input",
            &Module::installInchInputMethod,
            "install_inch_input()\n\n"
            "Every size box takes inches written three ways while lengths show in inches (engine batch 1):\n"
            "decimal (2.5), thou (.125, shown \"125 thou\", the wheel stepping a thou) and fractions (1 1/4,\n"
            "the wheel stepping a 64th). Through FreeCAD's QuantitySpinBox style hook (docs/CORE_PATCHES.md)."
        );
        add_varargs_method(
            "inch_style",
            &Module::inchStyle,
            "inch_style(text) -> 'decimal', 'thou', 'fraction' or None\n\n"
            "For tests: the style a size box's text is written in (None: it doesn't tell)."
        );
        add_varargs_method(
            "inch_readable",
            &Module::inchReadableMethod,
            "inch_readable(text) -> str or None\n\n"
            "For tests: a fraction (\"1 1/4 in\") written as FreeCAD reads it (\"1.25 in\"); None if none in it."
        );
        add_varargs_method(
            "inch_text",
            &Module::inchTextMethod,
            "inch_text(millimeters, style) -> str or None\n\n"
            "For tests: a size shown in a style ('thou', 'fraction'); None for FreeCAD's own decimal, or a\n"
            "fraction that isn't a 64th."
        );
        add_varargs_method(
            "inch_stepped",
            &Module::inchSteppedMethod,
            "inch_stepped(millimeters, style, steps) -> float or None\n\n"
            "For tests: the size `steps` wheel notches away in a style (a 64th, a thou); None for decimal."
        );
        add_varargs_method(
            "set_field",
            &Module::setField,
            "set_field(object_name, value) -> bool\n\n"
            "Sets the main window's visible size box with that object name (a task panel's \"lengthEdit\")\n"
            "to `value`, in its unit's base (millimeters for a length), as typing it would: the panel\n"
            "takes it. False if no such box shows."
        );
        add_varargs_method(
            "view_boxes",
            &Module::viewBoxes,
            "view_boxes() -> [text, ...]\n\n"
            "For tests: the size boxes showing in the 3D view (a sketch tool's), by their text."
        );
        add_varargs_method(
            "focus_widget",
            &Module::focusWidget,
            "focus_widget() -> (class name, is a size box in the 3D view, its text) or None\n\n"
            "For tests: what keys typed now would go to."
        );
        add_varargs_method(
            "focus_tree",
            &Module::focusTree,
            "focus_tree() -> str or False\n\n"
            "For tests: gives the Model tree the keyboard focus with the picked item current, as a click\n"
            "on it does (then {F2} renames it). Returns that item's text (\"\" if none yet: FreeCAD's tree\n"
            "follows a pick a moment later), False if there is no tree."
        );
        add_varargs_method(
            "start_picking",
            &Module::startPicking,
            "start_picking() -> bool\n\n"
            "Presses the open task panel's \"Select\" button (Part Design's Fillet and Chamfer), so clicks\n"
            "on the model add or take out edges straight away, as in Fusion (PLAN 3.11). Does nothing if\n"
            "it is off limits (\"Use All Edges\") or already pressed. Returns True if it pressed it."
        );
        add_varargs_method(
            "selection_gate",
            &Module::selectionGate,
            "selection_gate() -> bool\n\n"
            "Whether FreeCAD limits what a click can pick (a selection gate): a task panel picking something\n"
            "itself, as Extrude's face to extrude up to or Revolve's axis. Studio leaves those clicks to it\n"
            "(PLAN 3.16)."
        );
        add_varargs_method(
            "set_drawing_method",
            &Module::setDrawingMethod,
            "set_drawing_method(index) -> bool\n\n"
            "Switches the sketch tool being used to another way of drawing (PLAN 3.12): picks `index` in\n"
            "the first list of the tool's settings panel, the one FreeCAD's M key steps through (a\n"
            "rectangle: 0 two corners, 1 center, 2 three corners, 3 center and two corners). False if no\n"
            "tool panel shows that list; ValueError if the index is outside it."
        );
        add_varargs_method(
            "set_tool_parameter",
            &Module::setToolParameter,
            "set_tool_parameter(number, value) -> bool\n\n"
            "Sets the number box `number` (1 to 10) of the sketch tool's settings panel, as typing it would\n"
            "(a pattern's Elements is 1). False if no tool panel shows that box."
        );
        add_varargs_method(
            "style_color",
            &Module::styleColor,
            "style_color(token) -> '#RRGGBB' or None\n\n"
            "The color a FreeCAD style token gives, as FreeCAD's own users of it read it (e.g. Part\n"
            "Design's drag arrows, LinearGizmoBaseColor); None if no source defines the token."
        );
        add_varargs_method(
            "reload_style_tokens",
            &Module::reloadStyleTokens,
            "reload_style_tokens()\n\n"
            "FreeCAD keeps each style token's color once it has worked it out: makes it work them out\n"
            "again, after Studio changed the tokens (a switch between light and dark)."
        );
        add_varargs_method(
            "tasks_room",
            &Module::tasksRoom,
            "tasks_room() -> (area_height, cube)\n\n"
            "The main area's height as FreeCAD lays its floating panels out (less the tab bar) and the\n"
            "navigation cube's size, in px: what sizing the Tasks panel takes (PLAN 3.10)."
        );
        add_varargs_method(
            "follow_tasks",
            &Module::followTasks,
            "follow_tasks(changed=None) -> bool\n\n"
            "Has a solid Tasks panel (FreeCAD's \"Auto task\" mode) hide when its task ends (PLAN 3.10). FreeCAD\n"
            "never hides a floating panel holding the keyboard focus, and a task's fields have it (Extrude's\n"
            "length): once the task has ended the focus sits on the empty task view. It goes back to the 3D\n"
            "view, and FreeCAD checks its panels again, which it does itself on the task view's signal only\n"
            "when another panel shares the Tasks panel's side (OverlayManager::onTaskViewUpdate). Once; False\n"
            "if there is no task view. `changed()` is called when a task opens or ends, or changes what it\n"
            "shows, so the panel can be sized to it (engine batch 1); it is kept for the life of the app."
        );
        add_varargs_method(
            "tasks_fit",
            &Module::tasksFit,
            "tasks_fit() -> (needed, shown, hidden) or None\n\n"
            "The floating Tasks panel's height that would show all of its task, its height now and how much\n"
            "of the task is scrolled out of view, in px; None while no task is open (PLAN 3.10, engine\n"
            "batch 1: \"so that everything is in view\")."
        );
        add_varargs_method(
            "hold_task_focus",
            &Module::holdTaskFocus,
            "hold_task_focus() -> None\n\n"
            "Call after writing a setting of FreeCAD's floating Tasks panel: FreeCAD takes its panels out and\n"
            "puts them back for it, and a field of the panel that loses the keys then gets them back (PLAN 3.10)."
        );
        add_varargs_method(
            "tasks_panel_rect",
            &Module::tasksPanelRect,
            "tasks_panel_rect() -> (x, y, width, height) or None\n\n"
            "For tests: where the floating Tasks panel (FreeCAD's OverlayRight) shows, in the main area's\n"
            "pixels from its top left; None while it's hidden."
        );
        add_varargs_method(
            "add_task_panel",
            &Module::addTaskPanel,
            "add_task_panel(widget) -> bool\n\n"
            "Shows a Studio widget at the top of the Tasks panel of the active document, above the open\n"
            "dialog's boxes (FreeCAD's contextual panels): a tool's panel while a sketch is edited, whose own\n"
            "dialog holds the Tasks panel (PLAN 4.1). FreeCAD owns it from then on and deletes it when it is\n"
            "taken out (remove_task_panel) or the Tasks panel goes: make it with a parent, so Python doesn't\n"
            "delete it too, and don't use it once taken out. False without a task view or document."
        );
        add_varargs_method(
            "task_titles",
            &Module::taskTitles,
            "task_titles() -> [str]\n\n"
            "The titles of the open task's boxes, top to bottom ([] with no task view)."
        );
        add_varargs_method(
            "set_task_title",
            &Module::setTaskTitle,
            "set_task_title(old, new) -> bool\n\n"
            "Retitles the open task's boxes titled `old` (\"Pad Parameters\" -> \"Extrude\": POLISH #44); False\n"
            "if none is."
        );
        add_varargs_method(
            "front_window",
            &Module::frontWindow,
            "front_window() -> str\n\n"
            "The title of the window in front, as its tab has it ('' with none open), for the toolbar that\n"
            "follows it. PLAN 7.7: a drawing's sheet has its own tools."
        );
        add_varargs_method(
            "remove_task_panel",
            &Module::removeTaskPanel,
            "remove_task_panel(widget) -> bool\n\n"
            "Takes out a widget add_task_panel showed; FreeCAD deletes it. False if it isn't there."
        );
        add_varargs_method(
            "set_badge",
            &Module::setBadge,
            "set_badge(document, object, pixmap, tooltip) -> bool\n\n"
            "Puts a badge on an object's icon in the model tree (its top right corner; pixmap: an SVG's path,\n"
            "or empty for none) and sets its tree item's tooltip, for this session only (FreeCAD's\n"
            "ViewProvider::setBadge, docs/CORE_PATCHES.md). PLAN 5.3: a linked part whose file changed on\n"
            "disk. False if there is no such object."
        );
        add_varargs_method(
            "badge",
            &Module::getBadge,
            "badge(document, object) -> str\n\n"
            "The badge set_badge put on an object's tree icon ('' for none); None if there is no such object."
        );
        add_varargs_method(
            "tree_icon",
            &Module::treeIcon,
            "tree_icon(document, object, size=32) -> QImage\n\n"
            "For tests: an object's icon with its view provider's badges, as the model tree draws it\n"
            "(without the tree's own marks: hidden, error, recompute). None if there is no such object."
        );
        add_varargs_method(
            "drag_parts",
            &Module::dragParts,
            "drag_parts() -> int\n\n"
            "Every 3D view not yet watched gets Studio's part drag (PLAN 5.5): a part of the design's assembly\n"
            "grabbed and dragged moves as its joints allow, FreeCAD's drag without its assembly mode\n"
            "(docs/CORE_PATCHES.md). Call it again for views opened later; how many views were new."
        );
        initialize("Studio's C++ helpers for the shell (docs/adr/0007, 0008, 0010).");
    }

private:
    std::map<long, KeyEventGate*> gates;
    std::map<long, MouseReleaseWatch*> releaseWatches;
    FieldMenuGate* fieldMenu = nullptr;
    QPointer<Gui::TaskView::TaskView> followedTasks;  // follow_tasks
    QPointer<TasksWatch> tasksWatch;  // follow_tasks
    QPointer<TasksFocusKeeper> focusKeeper;  // hold_task_focus
    QPointer<Gui::View3DInventor> pickingOff;  // view_picking: the view it is off in, and how it was
    bool pickingWasOn = true;
    SectionView sectionView;
    // set_look: each 3D view's look, dropped when the view closes
    std::map<Gui::View3DInventor*, std::unique_ptr<ViewLook>> looks;
    long nextGateId = 1;
    SizeBoxTyping* sizeBoxTyping = nullptr;

    Py::Object addKeyFilter(const Py::Tuple& args)
    {
        PyObject* callback = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "O", &callback)) {
            throw Py::Exception();
        }
        if (!PyCallable_Check(callback)) {
            throw Py::TypeError("add_key_filter() needs a callable");
        }
        auto* gate = new KeyEventGate(Py::Object(callback));
        qApp->installEventFilter(gate);
        const long id = nextGateId++;
        gates[id] = gate;
        return Py::Long(id);
    }

    Py::Object watchMouseRelease(const Py::Tuple& args)
    {
        PyObject* callback = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "O", &callback)) {
            throw Py::Exception();
        }
        if (!PyCallable_Check(callback)) {
            throw Py::TypeError("watch_mouse_release() needs a callable");
        }
        auto* watch = new MouseReleaseWatch(Py::Object(callback));
        qApp->installEventFilter(watch);
        const long id = nextGateId++;
        releaseWatches[id] = watch;
        return Py::Long(id);
    }

    Py::Object unwatchMouseRelease(const Py::Tuple& args)
    {
        long id = 0;
        if (!PyArg_ParseTuple(args.ptr(), "l", &id)) {
            throw Py::Exception();
        }
        auto found = releaseWatches.find(id);
        if (found != releaseWatches.end()) {
            qApp->removeEventFilter(found->second);
            found->second->release();
            found->second->deleteLater();  // it may be the one calling back now
            releaseWatches.erase(found);
        }
        return Py::None();
    }

    Py::Object section(const Py::Tuple& args)
    {
        float px = 0, py = 0, pz = 0, nx = 0, ny = 0, nz = 0, size = 0;
        if (!PyArg_ParseTuple(args.ptr(), "fffffff", &px, &py, &pz, &nx, &ny, &nz, &size)) {
            throw Py::Exception();
        }
        auto* view = qobject_cast<Gui::View3DInventor*>(Gui::getMainWindow()->activeWindow());
        if (!view || SbVec3f(nx, ny, nz).length() < 1e-9F) {
            return Py::False();
        }
        return Py::Boolean(sectionView.on(view, SbVec3f(px, py, pz), SbVec3f(nx, ny, nz), size));
    }

    Py::Object setLook(const Py::Tuple& args)
    {
        PyObject* shadowsArg = nullptr;
        PyObject* grayArg = nullptr;
        PyObject* shinyArg = nullptr;
        char* floorHex = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "OOOs", &shadowsArg, &grayArg, &shinyArg, &floorHex)) {
            throw Py::Exception();
        }
        const bool shadows = PyObject_IsTrue(shadowsArg) != 0;
        const auto material = PyObject_IsTrue(grayArg) ? ViewLook::Gray
            : PyObject_IsTrue(shinyArg)                 ? ViewLook::Shiny
                                                        : ViewLook::Own;
        const QColor floorRgb(QString::fromUtf8(floorHex));
        for (auto* view : allViews()) {
            auto found = looks.find(view);
            if (!shadows) {
                if (found != looks.end()) {
                    looks.erase(found);  // puts the objects back
                }
                continue;
            }
            if (found == looks.end()) {
                auto look = makeLook(view);
                if (!look) {
                    continue;
                }
                found = looks.emplace(view, std::move(look)).first;
                QObject::connect(view, &QObject::destroyed, [this, view]() { looks.erase(view); });
            }
            found->second->set(material, floorRgb);
        }
        return Py::None();
    }

    Py::Object look(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        auto* view = qobject_cast<Gui::View3DInventor*>(Gui::getMainWindow()->activeWindow());
        auto found = view ? looks.find(view) : looks.end();
        if (found == looks.end()) {
            return Py::TupleN(Py::False(), Py::False(), Py::False(), Py::None());
        }
        const ViewLook& viewLook = *found->second;
        const auto height = viewLook.floorHeight();
        return Py::TupleN(
            Py::True(),
            Py::Boolean(viewLook.material() == ViewLook::Gray),
            Py::Boolean(viewLook.material() == ViewLook::Shiny),
            height ? Py::Object(Py::Float(*height)) : Py::None()
        );
    }

    static std::vector<Gui::View3DInventor*> allViews()
    {
        std::vector<Gui::View3DInventor*> views;
        for (App::Document* document : App::GetApplication().getDocuments()) {
            Gui::Document* gui = Gui::Application::Instance->getDocument(document);
            if (!gui) {
                continue;
            }
            for (Gui::MDIView* view : gui->getMDIViewsOfType(Gui::View3DInventor::getClassTypeId())) {
                views.push_back(static_cast<Gui::View3DInventor*>(view));
            }
        }
        return views;
    }

    static std::unique_ptr<ViewLook> makeLook(Gui::View3DInventor* view)
    {
        SoSearchAction search;
        search.setName(SbName("ObjectGroup"));  // FreeCAD's group of every view provider's scene
        search.setInterest(SoSearchAction::FIRST);
        search.apply(view->getViewer()->getSceneGraph());
        SoPath* path = search.getPath();
        if (!path || path->getLength() < 2) {
            return nullptr;
        }
        auto* objects = dynamic_cast<SoGroup*>(path->getTail());
        auto* parent = dynamic_cast<SoGroup*>(path->getNodeFromTail(1));
        if (!objects || !parent) {
            return nullptr;
        }
        return std::make_unique<ViewLook>(parent, objects);
    }

    Py::Object drawStyle(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        auto* view = qobject_cast<Gui::View3DInventor*>(Gui::getMainWindow()->activeWindow());
        if (!view) {
            return Py::None();
        }
        return Py::String(view->getViewer()->getOverrideMode());
    }

    Py::Object sectionOff(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        sectionView.off();
        return Py::None();
    }

    Py::Object sectionPlane(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        if (!sectionView.isOn()) {
            return Py::None();
        }
        const SbVec3f p = sectionView.point();
        const SbVec3f n = sectionView.normal();
        return Py::TupleN(
            Py::TupleN(Py::Float(p[0]), Py::Float(p[1]), Py::Float(p[2])),
            Py::TupleN(Py::Float(n[0]), Py::Float(n[1]), Py::Float(n[2]))
        );
    }

    Py::Object sectionDrag(const Py::Tuple& args)
    {
        float distance = 0;
        if (!PyArg_ParseTuple(args.ptr(), "f", &distance)) {
            throw Py::Exception();
        }
        sectionView.drag(distance);
        return Py::None();
    }

    Py::Object addFieldMenu(const Py::Tuple& args)
    {
        PyObject* items = nullptr;
        PyObject* chosen = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "OO", &items, &chosen)) {
            throw Py::Exception();
        }
        if (!PyCallable_Check(items) || !PyCallable_Check(chosen)) {
            throw Py::TypeError("add_field_menu() needs two callables");
        }
        if (fieldMenu) {
            qApp->removeEventFilter(fieldMenu);
            fieldMenu->release();
            fieldMenu->deleteLater();
        }
        fieldMenu = new FieldMenuGate(Py::Object(items), Py::Object(chosen));
        qApp->installEventFilter(fieldMenu);
        return Py::None();
    }

    Py::Object rightClickField(const Py::Tuple& args)
    {
        char* name = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "s", &name)) {
            throw Py::Exception();
        }
        for (auto* box : Gui::getMainWindow()->findChildren<Gui::QuantitySpinBox*>(QString::fromUtf8(name))) {
            if (!box->isVisible()) {
                continue;
            }
            const QPoint local = box->rect().center();
            // Posted, as the window system delivers it: a menu that waits (exec) then runs from the
            // event loop, where a test's timer can still read and close it.
            QCoreApplication::postEvent(
                box,
                new QContextMenuEvent(QContextMenuEvent::Mouse, local, box->mapToGlobal(local))
            );
            return Py::None();
        }
        throw Py::KeyError(std::string("no visible size box named ") + name);
    }

    Py::Object choosePopup(const Py::Tuple& args)
    {
        char* label = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "s", &label)) {
            throw Py::Exception();
        }
        auto* menu = qobject_cast<QMenu*>(QApplication::activePopupWidget());
        if (!menu) {
            return Py::False();
        }
        const QString wanted = QString::fromUtf8(label);
        for (QAction* action : menu->actions()) {
            // The name alone also matches an item showing its key after a tab ("Section\tX").
            const QString text = QString(action->text()).remove(QLatin1Char('&'));
            if ((text == wanted || text.section(QLatin1Char('\t'), 0, 0) == wanted) && action->isEnabled()) {
                menu->close();
                action->trigger();
                return Py::True();
            }
        }
        return Py::False();
    }

    Py::Object declaredShortcut(const Py::Tuple& args)
    {
        char* name = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "s", &name)) {
            throw Py::Exception();
        }
        Gui::Command* command = Gui::Application::Instance->commandManager().getCommandByName(name);
        if (!command) {
            throw Py::KeyError(name);
        }
        const char* accel = command->getAccel();
        return Py::String(accel ? accel : "");
    }

    Py::Object removeKeyFilter(const Py::Tuple& args)
    {
        long id = 0;
        if (!PyArg_ParseTuple(args.ptr(), "l", &id)) {
            throw Py::Exception();
        }
        auto found = gates.find(id);
        if (found != gates.end()) {
            qApp->removeEventFilter(found->second);
            delete found->second;
            gates.erase(found);
        }
        return Py::None();
    }

    Py::Object addIcons(const Py::Tuple& args)
    {
        PyObject* mapping = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "O!", &PyDict_Type, &mapping)) {
            throw Py::Exception();
        }
        Py::Dict drawings(mapping);
        Py::List paths = drawings.keys();
        long added = 0;
        for (Py::List::size_type i = 0; i < paths.length(); ++i) {
            const std::string path = Py::String(paths[i]).as_std_string("utf-8");
            const QPixmap pixmap = drawing(QString::fromStdString(path), 32);
            if (pixmap.isNull()) {
                throw Py::ValueError("not a drawing: " + path);
            }
            Py::Sequence names(drawings.getItem(paths[i]));
            for (Py::Sequence::size_type j = 0; j < names.length(); ++j) {
                const std::string name = Py::String(names[j]).as_std_string("utf-8");
                Gui::BitmapFactory().addPixmapToCache(name.c_str(), pixmap);
            }
            ++added;
        }
        return Py::Long(added);
    }

    Py::Object stylePanels(const Py::Tuple& args)
    {
        char* groupBackground = nullptr;
        char* groupText = nullptr;
        char* iconColor = nullptr;
        char* statusText = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "ssss", &groupBackground, &groupText, &iconColor, &statusText)) {
            throw Py::Exception();
        }
        Gui::MainWindow* main = Gui::getMainWindow();
        if (!main) {
            return Py::None();
        }
        for (auto* editor : propertyEditors(main)) {
            editor->setProperty("groupBackground", QBrush(QColor(QString::fromUtf8(groupBackground))));
            editor->setProperty("groupTextColor", QColor(QString::fromUtf8(groupText)));
            editor->viewport()->update();
        }
        for (auto* tabs : main->findChildren<QTabWidget*>(QStringLiteral("propertyTab"))) {
            tabs->setDocumentMode(true);  // no frame: the area matches the model tree above it
        }
        const QColor ink(QString::fromUtf8(iconColor));
        for (QAction* action : titleActions(main)) {
            if (!action->property(OriginalIcon).isValid()) {  // tint FreeCAD's icon, not a tinted copy
                action->setProperty(OriginalIcon, QVariant::fromValue(action->icon()));
            }
            action->setIcon(tinted(action->property(OriginalIcon).value<QIcon>(), ink));
        }
        // FreeCAD's own normal-message style (Gui::StatusBarObserver), with the new color.
        main->statusBar()->setStyleSheet(
            QStringLiteral("#statusBar{color: %1}").arg(QString::fromUtf8(statusText))
        );
        return Py::None();
    }

    Py::Object panelStyle(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        Py::Dict result;
        Gui::MainWindow* main = Gui::getMainWindow();
        if (!main) {
            return result;
        }
        Py::List rows;
        for (auto* editor : propertyEditors(main)) {
            Py::Tuple row(2);
            row.setItem(0, colorName(editor->property("groupBackground").value<QBrush>().color()));
            row.setItem(1, colorName(editor->property("groupTextColor").value<QColor>()));
            rows.append(row);
        }
        result.setItem("group_rows", rows);
        Py::List flat;
        for (auto* tabs : main->findChildren<QTabWidget*>(QStringLiteral("propertyTab"))) {
            flat.append(Py::Boolean(tabs->documentMode()));
        }
        result.setItem("flat_property_area", flat);
        Py::Dict icons;
        for (QAction* action : titleActions(main)) {
            QByteArray png;
            QBuffer buffer(&png);
            buffer.open(QIODevice::WriteOnly);
            action->icon().pixmap(32, 32).save(&buffer, "PNG");
            icons.setItem(
                action->data().toString().toStdString(),
                Py::Object(PyBytes_FromStringAndSize(png.constData(), png.size()), true)
            );
        }
        result.setItem("title_icons", icons);
        Py::List labels;
        for (auto* label : main->statusBar()->findChildren<QLabel*>()) {
            if (label->objectName() == QLatin1String("StudioHint") || !label->styleSheet().isEmpty()) {
                continue;
            }
            Py::Tuple entry(2);
            const QString name = label->objectName().isEmpty() ? label->text() : label->objectName();
            entry.setItem(0, Py::String(name.toStdString()));
            entry.setItem(1, colorName(label->palette().color(label->foregroundRole())));
            labels.append(entry);
        }
        result.setItem("status_labels", labels);
        Py::List views;
        for (auto* view : main->findChildren<QAbstractItemView*>()) {
            if (view->inherits("Gui::TreeWidget") || view->inherits("Gui::PropertyEditor::PropertyEditor")) {
                Py::Tuple entry(2);
                entry.setItem(0, Py::String(view->metaObject()->className()));
                entry.setItem(1, Py::Boolean(view->viewport()->autoFillBackground()));
                views.append(entry);
            }
        }
        result.setItem("views", views);
        return result;
    }

    Py::Object unitsChanged(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        Gui::Application::Instance->onUpdate();
        if (Gui::MainWindow* main = Gui::getMainWindow()) {
            for (auto* editor : propertyEditors(main)) {
                editor->viewport()->update();
            }
        }
        return Py::None();
    }

    Py::Object installSizeBoxTyping(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        if (!sizeBoxTyping) {
            sizeBoxTyping = new SizeBoxTyping();
            qApp->installEventFilter(sizeBoxTyping);
        }
        return Py::None();
    }

    Py::Object onHover(const Py::Tuple& args)
    {
        PyObject* callable = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "O", &callable)) {
            throw Py::Exception();
        }
        if (callable != Py_None && PyCallable_Check(callable) == 0) {
            throw Py::TypeError("on_hover takes something to call, or None");
        }
        HoverCue::instance().setListener(callable);
        return Py::None();
    }

    Py::Object hoverCue(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        return HoverCue::instance().state();
    }

    Py::Object viewGlobal(const Py::Tuple& args)
    {
        double x = 0;
        double y = 0;
        double z = 0;
        if (!PyArg_ParseTuple(args.ptr(), "ddd", &x, &y, &z)) {
            throw Py::Exception();
        }
        Gui::View3DInventorViewer* viewer = activeViewer();
        const SbVec2s point = viewer->getPointOnViewport(SbVec3f(float(x), float(y), float(z)));
        const SbVec2s size = viewer->getSoRenderManager()->getViewportRegion().getViewportSizePixels();
        const double ratio = viewer->getGLWidget()->devicePixelRatioF();
        const QPoint local(int(point[0] / ratio), int((size[1] - point[1] - 1) / ratio));
        const QPoint global = viewer->getGLWidget()->mapToGlobal(local);
        Py::Tuple result(2);
        result.setItem(0, Py::Long(global.x()));
        result.setItem(1, Py::Long(global.y()));
        return result;
    }

    Py::Object viewFrame(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        QWidget* widget = activeViewer()->getGLWidget();
        const QPoint corner = widget->mapToGlobal(QPoint(0, 0));
        Py::Tuple result(4);
        result.setItem(0, Py::Long(corner.x()));
        result.setItem(1, Py::Long(corner.y()));
        result.setItem(2, Py::Long(widget->width()));
        result.setItem(3, Py::Long(widget->height()));
        return result;
    }

    Py::Object onDrag(const Py::Tuple& args)
    {
        PyObject* callable = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "O", &callable)) {
            throw Py::Exception();
        }
        if (callable != Py_None && PyCallable_Check(callable) == 0) {
            throw Py::TypeError("on_drag takes something to call, or None");
        }
        PartDrag::setListener(callable);
        return Py::None();
    }

    Py::Object viewPoint(const Py::Tuple& args)
    {
        double x = 0;
        double y = 0;
        double z = 0;
        if (!PyArg_ParseTuple(args.ptr(), "ddd", &x, &y, &z)) {
            throw Py::Exception();
        }
        Gui::View3DInventorViewer* viewer = activeViewer();
        const SbVec2s point = viewer->getPointOnViewport(SbVec3f(float(x), float(y), float(z)));
        const SbVec2s size = viewer->getSoRenderManager()->getViewportRegion().getViewportSizePixels();
        const double ratio = viewer->getGLWidget()->devicePixelRatioF();
        Py::Tuple result(2);
        result.setItem(0, Py::Float(point[0] / ratio));
        result.setItem(1, Py::Float((size[1] - point[1] - 1) / ratio));
        return result;
    }

    Py::Object recoveryFileDue(const Py::Tuple& args)
    {
        const char* name = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "s", &name)) {
            throw Py::Exception();
        }
        for (QObject* child : qApp->children()) {
            if (qstrcmp(child->metaObject()->className(), "Gui::AutoSaver") == 0) {
                return Py::Boolean(QMetaObject::invokeMethod(
                    child,
                    "saveInPause",
                    Qt::DirectConnection,
                    Q_ARG(QString, QString::fromUtf8(name))
                ));
            }
        }
        return Py::Boolean(false);
    }

    Py::Object viewSize(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        QWidget* widget = activeViewer()->getGLWidget();
        Py::Tuple result(2);
        result.setItem(0, Py::Long(widget->width()));
        result.setItem(1, Py::Long(widget->height()));
        return result;
    }

    Py::Object viewMouse(const Py::Tuple& args)
    {
        char* action = nullptr;
        double px = 0;
        double py = 0;
        if (!PyArg_ParseTuple(args.ptr(), "sdd", &action, &px, &py)) {
            throw Py::Exception();
        }
        QWidget* widget = activeViewer()->getGLWidget();
        const QPointF local(px, py);
        const QPointF global = widget->mapToGlobal(local);
        auto send = [&](QEvent::Type type, Qt::MouseButton button, Qt::MouseButtons buttons) {
            QMouseEvent event(type, local, global, button, buttons, Qt::NoModifier);
            QApplication::sendEvent(widget, &event);
        };
        const std::string what(action);
        if (what == "move") {
            send(QEvent::MouseMove, Qt::NoButton, Qt::NoButton);
        }
        else if (what == "press" || what == "click") {
            send(QEvent::MouseMove, Qt::NoButton, Qt::NoButton);
            send(QEvent::MouseButtonPress, Qt::LeftButton, Qt::LeftButton);
            if (what == "click") {
                send(QEvent::MouseButtonRelease, Qt::LeftButton, Qt::NoButton);
            }
        }
        else if (what == "release") {
            send(QEvent::MouseButtonRelease, Qt::LeftButton, Qt::NoButton);
        }
        else if (what == "right_click") {
            send(QEvent::MouseMove, Qt::NoButton, Qt::NoButton);
            send(QEvent::MouseButtonPress, Qt::RightButton, Qt::RightButton);
            send(QEvent::MouseButtonRelease, Qt::RightButton, Qt::NoButton);
        }
        else {
            throw Py::ValueError("action is 'move', 'press', 'release', 'click' or 'right_click'");
        }
        return Py::None();
    }

    Py::Object viewPicking(const Py::Tuple& args)
    {
        PyObject* onArg = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "O", &onArg)) {
            throw Py::Exception();
        }
        if (PyObject_IsTrue(onArg) != 0) {
            if (!pickingOff) {
                return Py::False();
            }
            pickingOff->getViewer()->setSelectionEnabled(pickingWasOn);
            pickingOff = nullptr;
            return Py::True();
        }
        Gui::MainWindow* main = Gui::getMainWindow();
        auto* view = main ? qobject_cast<Gui::View3DInventor*>(main->activeWindow()) : nullptr;
        if (!view) {
            return Py::False();
        }
        if (pickingOff != view) {
            if (pickingOff) {  // another view's, still off: back on first
                pickingOff->getViewer()->setSelectionEnabled(pickingWasOn);
            }
            pickingWasOn = view->getViewer()->isSelectionEnabled();
            pickingOff = view;
        }
        view->getViewer()->setSelectionEnabled(false);
        return Py::True();
    }

    Py::Object popupMenu(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        auto* menu = qobject_cast<QMenu*>(QApplication::activePopupWidget());
        if (!menu) {
            return Py::None();
        }
        Py::List items;
        for (QAction* action : menu->actions()) {
            if (!action->isSeparator() && action->isVisible()) {
                items.append(Py::String(action->text().remove(QLatin1Char('&')).toStdString()));
            }
        }
        return items;
    }

    Py::Object closePopups(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        int closed = 0;
        // A menu that refuses to close would stay the active popup: stop rather than loop forever.
        for (QWidget* popup = QApplication::activePopupWidget(); popup && closed < 16;
             popup = QApplication::activePopupWidget()) {
            if (!popup->close()) {
                break;
            }
            ++closed;
        }
        return Py::Long(closed);
    }

    Py::Object typeKeys(const Py::Tuple& args)
    {
        char* utf8 = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "s", &utf8)) {
            throw Py::Exception();
        }
        const QString text = QString::fromUtf8(utf8);
        for (qsizetype i = 0; i < text.size(); ++i) {
            int key = 0;
            QString typed;
            if (text[i] == QLatin1Char('{')) {
                const qsizetype end = text.indexOf(QLatin1Char('}'), i);
                if (end < 0) {
                    throw Py::ValueError("unclosed { in keys");
                }
                key = keyForName(text.mid(i + 1, end - i - 1));
                if (key == Qt::Key_Tab) {
                    typed = QStringLiteral("\t");
                }
                else if (key == Qt::Key_Return) {
                    typed = QStringLiteral("\r");
                }
                i = end;
            }
            else {
                key = keyForCharacter(text[i]);
                typed = text[i];
            }
            if (key == 0) {
                throw Py::ValueError("no key for " + text.mid(i, 1).toStdString());
            }
            QWidget* target = keyTarget();  // may change after each key, e.g. after Tab
            if (!target) {
                throw Py::RuntimeError("nothing has the keyboard focus");
            }
            QKeyEvent press(QEvent::KeyPress, key, Qt::NoModifier, typed);
            QApplication::sendEvent(target, &press);
            if ((target = keyTarget())) {
                QKeyEvent release(QEvent::KeyRelease, key, Qt::NoModifier, typed);
                QApplication::sendEvent(target, &release);
            }
            QApplication::processEvents();
        }
        return Py::None();
    }

    Py::Object startPicking(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        Gui::TaskView::TaskView* tasks = Gui::Control().taskPanel();
        if (tasks == nullptr) {
            return Py::False();
        }
        // FreeCAD's dress-up panels (TaskDressUpParameters) name their pick toggle buttonRefSel.
        for (QToolButton* button : tasks->findChildren<QToolButton*>(QStringLiteral("buttonRefSel"))) {
            if (button->isCheckable() && button->isEnabled() && !button->isChecked()) {
                button->setChecked(true);  // the panel's toggled slot starts picking
                return Py::True();
            }
        }
        return Py::False();
    }

    Py::Object selectionGate(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        return Py::Boolean(Gui::Selection().hasSelectionGate(nullptr));
    }

    Py::Object setDrawingMethod(const Py::Tuple& args)
    {
        int index = 0;
        if (!PyArg_ParseTuple(args.ptr(), "i", &index)) {
            throw Py::Exception();
        }
        Gui::TaskView::TaskView* tasks = Gui::Control().taskPanel();
        if (tasks == nullptr) {
            return Py::False();
        }
        for (QWidget* panel : tasks->findChildren<QWidget*>()) {
            // Sketcher's tool settings panel; its first list is the drawing method when a tool has several.
            if (qstrcmp(panel->metaObject()->className(), "SketcherGui::SketcherToolDefaultWidget") != 0) {
                continue;
            }
            auto* methods = panel->findChild<QComboBox*>(QStringLiteral("comboBox1"));
            if (methods == nullptr || !methods->isVisibleTo(panel)) {
                continue;
            }
            if (index < 0 || index >= methods->count()) {
                throw Py::ValueError(
                    "drawing method " + std::to_string(index) + " of " + std::to_string(methods->count())
                );
            }
            methods->setCurrentIndex(index);  // the tool follows its list (FreeCAD's controller)
            return Py::True();
        }
        return Py::False();
    }

    Py::Object setToolParameter(const Py::Tuple& args)
    {
        int number = 0;
        double value = 0.0;
        if (!PyArg_ParseTuple(args.ptr(), "id", &number, &value)) {
            throw Py::Exception();
        }
        static const char* const names[] = {"parameterOne", "parameterTwo",   "parameterThree", "parameterFour",
                                            "parameterFive", "parameterSix",  "parameterSeven", "parameterEight",
                                            "parameterNine", "parameterTen"};
        if (number < 1 || number > 10) {
            throw Py::ValueError("parameter number is 1 to 10");
        }
        Gui::TaskView::TaskView* tasks = Gui::Control().taskPanel();
        if (tasks == nullptr) {
            return Py::False();
        }
        for (QWidget* panel : tasks->findChildren<QWidget*>()) {
            if (qstrcmp(panel->metaObject()->className(), "SketcherGui::SketcherToolDefaultWidget") != 0) {
                continue;
            }
            auto* box = panel->findChild<Gui::QuantitySpinBox*>(QString::fromLatin1(names[number - 1]));
            if (box == nullptr || !box->isVisibleTo(panel)) {
                continue;
            }
            box->setValue(value);  // the tool follows its panel (FreeCAD's controller)
            return Py::True();
        }
        return Py::False();
    }

    Py::Object styleColor(const Py::Tuple& args)
    {
        char* name = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "s", &name)) {
            throw Py::Exception();
        }
        auto* manager = Base::provideService<Gui::StyleParameters::ParameterManager>();
        if (manager == nullptr || !manager->parameter(name)) {
            return Py::None();
        }
        // As FreeCAD's own users of a color token read it (e.g. Gui::LinearGizmo::updateColorTheme).
        const Gui::StyleParameters::ParameterDefinition<Base::Color> token {name, Base::Color(0.0F, 0.0F, 0.0F)};
        return Py::String(manager->resolve(token).asHexString());
    }

    Py::Object reloadStyleTokens(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        if (auto* manager = Base::provideService<Gui::StyleParameters::ParameterManager>()) {
            manager->reload();
        }
        return Py::None();
    }

    Py::Object tasksRoom(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        QMdiArea* area = Gui::getMainWindow()->getMdiArea();
        int height = area->geometry().height();
        if (auto* tabs = area->findChild<QTabBar*>()) {
            height -= tabs->height();  // as FreeCAD's OverlayManager counts it
        }
        return Py::TupleN(Py::Long(height), Py::Long(NaviCube::getNaviCubeSize()));
    }

    Py::Object followTasks(const Py::Tuple& args)
    {
        PyObject* callback = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "|O", &callback)) {
            throw Py::Exception();
        }
        Gui::TaskView::TaskView* tasks = Gui::Control().taskPanel();
        if (tasks == nullptr) {
            return Py::False();
        }
        if (followedTasks != tasks) {
            followedTasks = tasks;
            auto* watch = new TasksWatch(tasks);
            tasksWatch = watch;
            QObject::connect(tasks, &QStackedWidget::currentChanged, watch, [watch]() { watch->changed(); });
            QObject::connect(tasks, &Gui::TaskView::TaskView::taskUpdate, tasks, [tasks, watch]() {
                QTimer::singleShot(0, tasks, [tasks, watch]() {  // once the task view has finished changing
                    QWidget* focus = qApp->focusWidget();
                    if (tasks->isEmpty(false) && focus && (focus == tasks || tasks->isAncestorOf(focus))) {
                        if (QWidget* view = Gui::getMainWindow()->activeWindow()) {
                            view->setFocus(Qt::OtherFocusReason);
                        }
                        else {
                            focus->clearFocus();
                        }
                    }
                    Gui::OverlayManager::instance()->refresh();
                    watch->changed();
                });
            });
        }
        if (callback != nullptr && callback != Py_None && tasksWatch) {
            tasksWatch->setCallback(callback);
        }
        return Py::True();
    }

    /// The task's content in the Tasks panel: the scroll area of its page for the active document.
    static QScrollArea* tasksScrollArea()
    {
        Gui::TaskView::TaskView* tasks = Gui::Control().taskPanel();
        if (tasks == nullptr || tasks->isEmpty(false)) {
            return nullptr;
        }
        auto* page = qobject_cast<Gui::TaskView::TaskPanel*>(tasks->currentWidget());
        return page != nullptr ? page->scrollArea : nullptr;
    }

    /// The floating panel's height that shows all of the task: the panel as it is, less what its scroll
    /// area shows, plus what the task wants at the scroll area's width (its scroll bar not counted, so a
    /// panel that fits doesn't then lose the bar, widen its content and want less). 0 if unknown.
    static int tasksNeeded(QWidget* panel, QScrollArea* scroll)
    {
        QWidget* content = scroll->widget();
        if (content == nullptr) {
            return 0;
        }
        const int width = scroll->width() - 2 * scroll->frameWidth();
        QLayout* layout = content->layout();
        const int wanted = layout != nullptr && layout->hasHeightForWidth()
            ? layout->totalHeightForWidth(width)
            : content->sizeHint().height();
        return panel->height() - scroll->viewport()->height() + wanted;
    }

    Py::Object tasksFit(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        auto* panel = Gui::getMainWindow()->findChild<QTabWidget*>(QStringLiteral("OverlayRight"));
        QScrollArea* scroll = tasksScrollArea();
        if (panel == nullptr || scroll == nullptr) {
            return Py::None();
        }
        return Py::TupleN(
            Py::Long(tasksNeeded(panel, scroll)),
            Py::Long(panel->height()),
            Py::Long(scroll->verticalScrollBar()->maximum())
        );
    }

    Py::Object holdTaskFocus(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        if (!focusKeeper) {
            focusKeeper = new TasksFocusKeeper(Gui::getMainWindow());
        }
        focusKeeper->hold();
        return Py::None();
    }

    Py::Object tasksPanelRect(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        Gui::MainWindow* main = Gui::getMainWindow();
        auto* panel = main->findChild<QTabWidget*>(QStringLiteral("OverlayRight"));
        if (panel == nullptr || !panel->isVisible()) {
            return Py::None();
        }
        QPoint corner = panel->mapTo(main, QPoint(0, 0)) - main->getMdiArea()->mapTo(main, QPoint(0, 0));
        return Py::TupleN(
            Py::Long(corner.x()),
            Py::Long(corner.y()),
            Py::Long(panel->width()),
            Py::Long(panel->height())
        );
    }

    static Gui::ViewProvider* viewProviderOf(const char* document, const char* object)
    {
        App::Document* doc = App::GetApplication().getDocument(document);
        App::DocumentObject* obj = doc != nullptr ? doc->getObject(object) : nullptr;
        return obj != nullptr ? Gui::Application::Instance->getViewProvider(obj) : nullptr;
    }

    Py::Object setBadge(const Py::Tuple& args)
    {
        char* document = nullptr;
        char* object = nullptr;
        char* pixmap = nullptr;
        char* tip = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "ssss", &document, &object, &pixmap, &tip)) {
            throw Py::Exception();
        }
        Gui::ViewProvider* vp = viewProviderOf(document, object);
        if (vp == nullptr) {
            return Py::False();
        }
        vp->setBadge(pixmap);
        vp->signalChangeToolTip(QString::fromUtf8(tip));  // the tree item's tooltip
        return Py::True();
    }

    Py::Object getBadge(const Py::Tuple& args)
    {
        char* document = nullptr;
        char* object = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "ss", &document, &object)) {
            throw Py::Exception();
        }
        Gui::ViewProvider* vp = viewProviderOf(document, object);
        return vp != nullptr ? Py::Object(Py::String(vp->getBadge())) : Py::None();
    }

    Py::Object dragParts(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        long added = 0;
        for (Gui::View3DInventor* view : allViews()) {
            if (PartDrag::install(view->getViewer())) {
                ++added;
            }
        }
        return Py::Long(added);
    }

    Py::Object treeIcon(const Py::Tuple& args)
    {
        char* document = nullptr;
        char* object = nullptr;
        int size = 32;
        if (!PyArg_ParseTuple(args.ptr(), "ss|i", &document, &object, &size)) {
            throw Py::Exception();
        }
        Gui::ViewProvider* vp = viewProviderOf(document, object);
        if (vp == nullptr) {
            return Py::None();
        }
        QIcon icon = vp->mergeColorfulOverlayIcons(vp->getIcon());  // as the tree merges it
        Gui::PythonWrapper wrap;
        if (!wrap.loadGuiModule()) {
            return Py::None();
        }
        return wrap.fromQImage(icon.pixmap(size, size).toImage());
    }

    static QWidget* widgetFrom(PyObject* object)
    {
        Gui::PythonWrapper wrap;
        if (!wrap.loadWidgetsModule()) {
            return nullptr;
        }
        return qobject_cast<QWidget*>(wrap.toQObject(Py::Object(object)));
    }

    Py::Object addTaskPanel(const Py::Tuple& args)
    {
        PyObject* object = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "O", &object)) {
            throw Py::Exception();
        }
        QWidget* widget = widgetFrom(object);
        Gui::TaskView::TaskView* tasks = Gui::Control().taskPanel();
        App::Document* document = App::GetApplication().getActiveDocument();
        if (widget == nullptr || tasks == nullptr || document == nullptr) {
            return Py::False();
        }
        tasks->addContextualPanel(widget, document);
        return Py::Boolean(tasks->isAncestorOf(widget));  // FreeCAD adds it only for a document it shows
    }

    static QList<Gui::TaskView::TaskBox*> taskBoxes()
    {
        Gui::TaskView::TaskView* tasks = Gui::Control().taskPanel();
        return tasks ? tasks->findChildren<Gui::TaskView::TaskBox*>() : QList<Gui::TaskView::TaskBox*>();
    }

    Py::Object taskTitles(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        Py::List titles;
        for (Gui::TaskView::TaskBox* box : taskBoxes()) {
            titles.append(Py::String(box->headerText().toStdString()));
        }
        return titles;
    }

    Py::Object setTaskTitle(const Py::Tuple& args)
    {
        char* old = nullptr;
        char* title = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "ss", &old, &title)) {
            throw Py::Exception();
        }
        bool found = false;
        for (Gui::TaskView::TaskBox* box : taskBoxes()) {
            if (box->headerText() == QString::fromUtf8(old)) {
                box->setHeaderText(QString::fromUtf8(title));
                found = true;
            }
        }
        return Py::Boolean(found);
    }

    Py::Object removeTaskPanel(const Py::Tuple& args)
    {
        PyObject* object = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "O", &object)) {
            throw Py::Exception();
        }
        QWidget* widget = widgetFrom(object);
        Gui::TaskView::TaskView* tasks = Gui::Control().taskPanel();
        if (widget == nullptr || tasks == nullptr) {
            return Py::False();
        }
        for (App::Document* document : App::GetApplication().getDocuments()) {
            tasks->removeContextualPanel(widget, document);  // the one holding it takes it out
        }
        return Py::True();
    }

    Py::Object focusField(const Py::Tuple& args)
    {
        char* name = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "s", &name)) {
            throw Py::Exception();
        }
        Gui::MainWindow* main = Gui::getMainWindow();
        for (QWidget* field : main->findChildren<QWidget*>(QString::fromUtf8(name))) {
            if (!inUse(field)) {
                continue;
            }
            if (auto* sizeBox = qobject_cast<Gui::QuantitySpinBox*>(field)) {
                sizeBox->selectNumber();
            }
            field->setFocus(Qt::OtherFocusReason);
            return Py::None();
        }
        throw Py::KeyError(std::string("no visible field named ") + name);
    }

    Py::Object commitTyping(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        QWidget* field = QApplication::focusWidget();
        if (field && qobject_cast<QLineEdit*>(field)
            && qobject_cast<QAbstractSpinBox*>(field->parentWidget())) {
            field = field->parentWidget();
        }
        if (!field || !(qobject_cast<QAbstractSpinBox*>(field) || qobject_cast<QLineEdit*>(field))) {
            return Py::False();
        }
        field->clearFocus();  // its focus-out takes the text, as FreeCAD's size box does on OK
        return Py::True();
    }

    Py::Object fieldText(const Py::Tuple& args)
    {
        char* name = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "s", &name)) {
            throw Py::Exception();
        }
        for (QWidget* field : Gui::getMainWindow()->findChildren<QWidget*>(QString::fromUtf8(name))) {
            if (!inUse(field)) {
                continue;
            }
            if (auto* spinBox = qobject_cast<QAbstractSpinBox*>(field)) {
                return Py::String(spinBox->text().toStdString());
            }
            if (auto* line = qobject_cast<QLineEdit*>(field)) {
                return Py::String(line->text().toStdString());
            }
        }
        return Py::None();
    }

    Py::Object wheelField(const Py::Tuple& args)
    {
        char* name = nullptr;
        int notches = 0;
        if (!PyArg_ParseTuple(args.ptr(), "si", &name, &notches)) {
            throw Py::Exception();
        }
        for (auto* box : Gui::getMainWindow()->findChildren<QAbstractSpinBox*>(QString::fromUtf8(name))) {
            if (!inUse(box)) {
                continue;
            }
            const QPointF at(box->width() / 2.0, box->height() / 2.0);
            const int step = notches < 0 ? -1 : 1;
            for (int i = 0; i != notches; i += step) {
                QWheelEvent wheel(
                    at,
                    box->mapToGlobal(at),
                    QPoint(),
                    QPoint(0, 120 * step),
                    Qt::NoButton,
                    Qt::NoModifier,
                    Qt::NoScrollPhase,
                    false
                );
                QApplication::sendEvent(box, &wheel);
            }
            return Py::True();
        }
        return Py::False();
    }

    Py::Object onConsole(const Py::Tuple& args)
    {
        PyObject* callback = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "O", &callback)) {
            throw Py::Exception();
        }
        if (!PyCallable_Check(callback)) {
            throw Py::TypeError("on_console: a callable is needed");
        }
        listenToConsole(callback);
        return Py::None();
    }

    static QString text(const Py::Object& value)
    {
        return QString::fromStdString(Py::String(value).as_std_string());
    }

    // studio.viewmodels.feature_layouts.Layout.as_dict()
    static PanelLayout layoutFrom(PyObject* given)
    {
        Py::Dict dict(given);
        PanelLayout layout;
        layout.marker = text(dict["marker"]);
        layout.size = text(dict["size"]);
        for (const auto& row : Py::List(dict["top"])) {
            Py::List pair(row);
            layout.top.emplace_back(text(pair[0]), text(pair[1]));
        }
        for (const auto& item : Py::Dict(dict["labels"])) {
            layout.labels.emplace_back(text(item.first), text(item.second));
        }
        for (const auto& item : Py::Dict(dict["lists"])) {
            std::vector<std::pair<QString, QString>> names;
            for (const auto& name : Py::Dict(item.second)) {
                names.emplace_back(text(name.first), text(name.second));
            }
            layout.lists.emplace_back(text(item.first), names);
        }
        for (const auto& name : Py::List(dict["replaced"])) {
            layout.replaced.push_back(text(name));
        }
        for (const auto& row : Py::List(dict["more"])) {
            std::vector<QString> names;
            for (const auto& name : Py::List(row)) {
                names.push_back(text(name));
            }
            layout.more.push_back(names);
        }
        layout.moreText = text(dict["more_text"]);
        layout.directions = Py::Boolean(dict["directions"]);
        layout.outputs = Py::Boolean(dict["outputs"]);
        Py::List twoWays(dict["two_ways"]);
        layout.twoWaysA = text(twoWays[0]);
        layout.oneWay = text(twoWays[1]);
        if (dict.hasKey("bar")) {
            for (const auto& row : Py::List(dict["bar"])) {
                Py::List pair(row);
                layout.bar.emplace_back(text(pair[0]), text(pair[1]));
            }
        }
        if (dict.hasKey("flip")) {
            layout.flip = text(dict["flip"]);
        }
        if (dict.hasKey("actions")) {
            for (const auto& row : Py::List(dict["actions"])) {
                std::vector<QString> names;
                for (const auto& name : Py::List(row)) {
                    names.push_back(text(name));
                }
                layout.actions.push_back(names);
            }
        }
        return layout;
    }

    Py::Object restyleExtrudeMethod(const Py::Tuple& args)
    {
        char* output = nullptr;
        PyObject* canSwitch = nullptr;
        PyObject* icons = nullptr;
        PyObject* given = nullptr;
        if (!PyArg_ParseTuple(
                args.ptr(),
                "sOO!O!",
                &output,
                &canSwitch,
                &PyDict_Type,
                &icons,
                &PyDict_Type,
                &given
            )) {
            throw Py::Exception();
        }
        std::map<std::string, QString> files;
        for (const auto& item : Py::Dict(icons)) {
            files[Py::String(item.first).as_std_string()] = QString::fromStdString(
                Py::String(item.second).as_std_string()
            );
        }
        return Py::Boolean(
            restyleExtrude(QString::fromUtf8(output), PyObject_IsTrue(canSwitch) == 1, files, layoutFrom(given))
        );
    }

    Py::Object onExtrudeOutput(const Py::Tuple& args)
    {
        PyObject* callback = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "O", &callback)) {
            throw Py::Exception();
        }
        if (!PyCallable_Check(callback)) {
            throw Py::TypeError("on_extrude_output: a callable is needed");
        }
        setExtrudeOutputCallback(callback);
        return Py::None();
    }

    // The main window's widgets with that object name, and those held in its graphics views' scenes (a spreadsheet's
    // table, held so to zoom it: ZoomableView)
    static QList<QWidget*> namedWidgets(const QString& name)
    {
        Gui::MainWindow* main = Gui::getMainWindow();
        QList<QWidget*> found = main->findChildren<QWidget*>(name);
        for (QGraphicsView* graphics : main->findChildren<QGraphicsView*>()) {
            const QList<QGraphicsItem*> items = graphics->scene() ? graphics->scene()->items() : QList<QGraphicsItem*>();
            for (QGraphicsItem* item : items) {
                auto* proxy = qgraphicsitem_cast<QGraphicsProxyWidget*>(item);
                if (QWidget* inside = proxy ? proxy->widget() : nullptr) {
                    if (inside->objectName() == name) {
                        found << inside;
                    }
                    found << inside->findChildren<QWidget*>(name);
                }
            }
        }
        return found;
    }

    static QWidget* namedWidget(const char* name, bool visibleOnly)
    {
        QWidget* hidden = nullptr;
        for (QWidget* widget : namedWidgets(QString::fromUtf8(name))) {
            if (widget->isVisible()) {
                return widget;
            }
            hidden = hidden ? hidden : widget;
        }
        return visibleOnly ? nullptr : hidden;
    }

    Py::Object clickWidget(const Py::Tuple& args)
    {
        char* name = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "s", &name)) {
            throw Py::Exception();
        }
        QWidget* widget = namedWidget(name, true);
        if (widget == nullptr) {
            return Py::False();
        }
        // FreeCAD's notification popup takes a press for itself when the real pointer rests on it
        // (NotificationLabel::eventFilter): a real click would close it first, and so does this one
        for (QWidget* top : QApplication::topLevelWidgets()) {
            if (top->isVisible() && top->objectName() == QStringLiteral("NotificationBox_label")) {
                top->hide();
            }
        }
        const QPointF at(widget->width() / 2.0, widget->height() / 2.0);
        const QPointF global = widget->mapToGlobal(at);
        QMouseEvent press(QEvent::MouseButtonPress, at, global, Qt::LeftButton, Qt::LeftButton, Qt::NoModifier);
        QApplication::sendEvent(widget, &press);
        QMouseEvent release(QEvent::MouseButtonRelease, at, global, Qt::LeftButton, Qt::NoButton, Qt::NoModifier);
        QApplication::sendEvent(widget, &release);
        return Py::True();
    }

    Py::Object clickInto(const Py::Tuple& args)
    {
        char* name = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "s", &name)) {
            throw Py::Exception();
        }
        QWidget* widget = namedWidget(name, true);
        if (widget == nullptr) {
            return Py::False();
        }
        QWidget* target = widget->findChild<QLineEdit*>();
        if (target == nullptr) {
            target = widget;
        }
        widget->setFocus(Qt::MouseFocusReason);  // what Qt does before a real press reaches the box
        const QPointF at(target->width() * 0.8, target->height() / 2.0);
        const QPointF global = target->mapToGlobal(at);
        QMouseEvent press(QEvent::MouseButtonPress, at, global, Qt::LeftButton, Qt::LeftButton, Qt::NoModifier);
        QApplication::sendEvent(target, &press);
        QMouseEvent release(QEvent::MouseButtonRelease, at, global, Qt::LeftButton, Qt::NoButton, Qt::NoModifier);
        QApplication::sendEvent(target, &release);
        return Py::True();
    }

    static void pressAndRelease(QWidget* widget, const QPointF& at)
    {
        const QPointF global = widget->mapToGlobal(at);
        QMouseEvent press(QEvent::MouseButtonPress, at, global, Qt::LeftButton, Qt::LeftButton, Qt::NoModifier);
        QApplication::sendEvent(widget, &press);
        QMouseEvent release(QEvent::MouseButtonRelease, at, global, Qt::LeftButton, Qt::NoButton, Qt::NoModifier);
        QApplication::sendEvent(widget, &release);
    }

    Py::Object clickCell(const Py::Tuple& args)
    {
        char* name = nullptr;
        int row = 0;
        int column = 0;
        if (!PyArg_ParseTuple(args.ptr(), "sii", &name, &row, &column)) {
            throw Py::Exception();
        }
        auto* view = qobject_cast<QAbstractItemView*>(namedWidget(name, true));
        if (view == nullptr || view->model() == nullptr) {
            return Py::False();
        }
        const QModelIndex cell = view->model()->index(row, column);
        if (!cell.isValid()) {
            return Py::False();
        }
        view->scrollTo(cell);
        const QRect rect = view->visualRect(cell);
        if (rect.isEmpty()) {
            return Py::False();
        }
        // held in a graphics view's scene (a spreadsheet's table): the click lands on the graphics view, which hands it on
        QGraphicsProxyWidget* proxy = view->window()->graphicsProxyWidget();
        QGraphicsScene* scene = proxy ? proxy->scene() : nullptr;
        if (scene && !scene->views().isEmpty()) {
            QGraphicsView* graphics = scene->views().constFirst();
            const QPointF inScene = proxy->mapToScene(QPointF(view->viewport()->mapTo(view->window(), rect.center())));
            graphics->setFocus(Qt::MouseFocusReason);
            pressAndRelease(graphics->viewport(), QPointF(graphics->mapFromScene(inScene)));
            return Py::True();
        }
        view->setFocus(Qt::MouseFocusReason);  // what Qt does before a real press reaches it
        pressAndRelease(view->viewport(), QPointF(rect.center()));
        return Py::True();
    }

    Py::Object clickItem(const Py::Tuple& args)
    {
        char* name = nullptr;
        char* text = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "ss", &name, &text)) {
            throw Py::Exception();
        }
        QWidget* holder = namedWidget(name, true);
        if (holder == nullptr) {
            return Py::None();
        }
        QList<QAbstractItemView*> views = holder->findChildren<QAbstractItemView*>();
        if (auto* own = qobject_cast<QAbstractItemView*>(holder)) {
            views.prepend(own);
        }
        for (QAbstractItemView* view : views) {
            QAbstractItemModel* model = view->model();
            if (!view->isVisible() || model == nullptr || model->rowCount() == 0) {
                continue;
            }
            const QModelIndexList found = model->match(
                model->index(0, 0),
                Qt::DisplayRole,
                QString::fromUtf8(text),
                1,
                Qt::MatchStartsWith | Qt::MatchRecursive | Qt::MatchWrap
            );
            if (found.isEmpty()) {
                continue;
            }
            const QModelIndex item = found.first();
            if (auto* tree = qobject_cast<QTreeView*>(view)) {
                for (QModelIndex up = item.parent(); up.isValid(); up = up.parent()) {
                    tree->expand(up);
                }
            }
            view->scrollTo(item);
            const QRect rect = view->visualRect(item);
            if (rect.isEmpty()) {
                continue;
            }
            view->setFocus(Qt::MouseFocusReason);  // what Qt does before a real press reaches it
            pressAndRelease(view->viewport(), QPointF(rect.center()));
            return Py::String(item.data(Qt::DisplayRole).toString().toStdString());
        }
        return Py::None();
    }

    Py::Object clickTab(const Py::Tuple& args)
    {
        char* text = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "s", &text)) {
            throw Py::Exception();
        }
        const QString wanted = QString::fromUtf8(text);
        for (QTabBar* bar : Gui::getMainWindow()->findChildren<QTabBar*>()) {
            if (!bar->isVisible()) {
                continue;
            }
            for (int i = 0; i < bar->count(); ++i) {
                if (bar->tabText(i).startsWith(wanted)) {
                    pressAndRelease(bar, QPointF(bar->tabRect(i).center()));
                    return Py::True();
                }
            }
        }
        return Py::False();
    }

    // Whether an icon is in colors, as FreeCAD's own are, not Studio's one gray or the mode's text color: a few strongly
    // colored pixels, not one tinted by antialiasing.
    static bool coloredIcon(const QIcon& icon)
    {
        if (icon.isNull()) {
            return false;
        }
        const QImage image = icon.pixmap(24, 24).toImage().convertToFormat(QImage::Format_ARGB32);
        int colored = 0;
        for (int y = 0; y < image.height(); ++y) {
            for (int x = 0; x < image.width(); ++x) {
                const QColor color = QColor::fromRgba(image.pixel(x, y));
                if (color.alpha() > 128 && color.hsvSaturation() > 90 && color.value() > 60) {
                    ++colored;
                }
            }
        }
        return colored >= 4;
    }

    Py::Object contactHit(const Py::Tuple& args)
    {
        const char* keyA = nullptr;
        const char* keyB = nullptr;
        PyObject* shapeA = nullptr;
        PyObject* shapeB = nullptr;
        PyObject* placementA = nullptr;
        PyObject* placementB = nullptr;
        if (!PyArg_ParseTuple(
                args.ptr(),
                "sO!O!sO!O!",
                &keyA,
                &Part::TopoShapePy::Type,
                &shapeA,
                &Base::PlacementPy::Type,
                &placementA,
                &keyB,
                &Part::TopoShapePy::Type,
                &shapeB,
                &Base::PlacementPy::Type,
                &placementB
            )) {
            throw Py::Exception();
        }
        bool hit = StudioGui::contactHit(
            keyA,
            static_cast<Part::TopoShapePy*>(shapeA)->getTopoShapePtr()->getShape(),
            *static_cast<Base::PlacementPy*>(placementA)->getPlacementPtr(),
            keyB,
            static_cast<Part::TopoShapePy*>(shapeB)->getTopoShapePtr()->getShape(),
            *static_cast<Base::PlacementPy*>(placementB)->getPlacementPtr()
        );
        return Py::Boolean(hit);
    }

    Py::Object inputHints(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        Gui::MainWindow* main = Gui::getMainWindow();
        auto* hints = main ? main->statusBar()->findChild<Gui::InputHintWidget*>() : nullptr;
        if (hints == nullptr) {
            return Py::String("");
        }
        QString text = QTextDocumentFragment::fromHtml(hints->text()).toPlainText();
        text.remove(QChar::ObjectReplacementCharacter);  // the keys' and the mouse's pictures
        return Py::String(text.simplified().toStdString());
    }

    Py::Object widgetState(const Py::Tuple& args)
    {
        char* name = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "s", &name)) {
            throw Py::Exception();
        }
        QWidget* widget = namedWidget(name, false);
        if (widget == nullptr) {
            return Py::None();
        }
        Gui::MainWindow* main = Gui::getMainWindow();
        QString text;
        bool checked = false;
        int index = -1;  // a list's item
        QIcon icon;  // a button's, or a list's item's
        if (auto* button = qobject_cast<QAbstractButton*>(widget)) {
            text = button->text();
            checked = button->isChecked();
            icon = button->icon();
        }
        else if (auto* label = qobject_cast<QLabel*>(widget)) {
            text = label->text();
        }
        else if (auto* spinBox = qobject_cast<QAbstractSpinBox*>(widget)) {
            text = spinBox->text();
        }
        else if (auto* combo = qobject_cast<QComboBox*>(widget)) {
            text = combo->currentText();
            index = combo->currentIndex();
            icon = index >= 0 ? combo->itemIcon(index) : QIcon();
        }
        const QPoint corner = widget->mapTo(main, QPoint(0, 0));
        Py::Dict state;
        state["visible"] = Py::Boolean(widget->isVisible());
        state["enabled"] = Py::Boolean(widget->isEnabled());
        state["checked"] = Py::Boolean(checked);
        state["index"] = Py::Long(index);
        state["text"] = Py::String(text.toStdString());
        state["icon_colored"] = Py::Boolean(coloredIcon(icon));
        state["rect"] = Py::TupleN(
            Py::Long(corner.x()),
            Py::Long(corner.y()),
            Py::Long(widget->width()),
            Py::Long(widget->height())
        );
        return state;
    }

    Py::Object setChoice(const Py::Tuple& args)
    {
        char* name = nullptr;
        int index = 0;
        if (!PyArg_ParseTuple(args.ptr(), "si", &name, &index)) {
            throw Py::Exception();
        }
        auto* combo = qobject_cast<QComboBox*>(namedWidget(name, false));
        if (combo == nullptr || index < 0 || index >= combo->count()) {
            return Py::False();
        }
        combo->setCurrentIndex(index);
        Q_EMIT combo->activated(index);  // as the user's pick: some panels follow only that
        return Py::True();
    }

    Py::Object setChecked(const Py::Tuple& args)
    {
        char* name = nullptr;
        PyObject* checked = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "sO", &name, &checked)) {
            throw Py::Exception();
        }
        auto* button = qobject_cast<QAbstractButton*>(namedWidget(name, false));
        if (button == nullptr) {
            return Py::False();
        }
        button->setChecked(PyObject_IsTrue(checked) == 1);
        return Py::True();
    }

    Py::Object installInchInputMethod(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        installInchInput();
        return Py::None();
    }

    static std::optional<InchStyle> inchStyleNamed(const std::string& name)
    {
        if (name == "decimal") {
            return InchStyle::Decimal;
        }
        if (name == "thou") {
            return InchStyle::Thou;
        }
        if (name == "fraction") {
            return InchStyle::Fraction;
        }
        return std::nullopt;
    }

    Py::Object inchStyle(const Py::Tuple& args)
    {
        char* text = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "s", &text)) {
            throw Py::Exception();
        }
        const auto style = inchStyleOf(QString::fromUtf8(text));
        if (!style) {
            return Py::None();
        }
        static const char* names[] = {"decimal", "thou", "fraction"};
        return Py::String(names[static_cast<int>(*style)]);
    }

    Py::Object inchReadableMethod(const Py::Tuple& args)
    {
        char* text = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "s", &text)) {
            throw Py::Exception();
        }
        const auto readable = inchReadable(QString::fromUtf8(text));
        return readable ? Py::Object(Py::String(readable->toStdString())) : Py::None();
    }

    Py::Object inchTextMethod(const Py::Tuple& args)
    {
        double millimeters = 0;
        char* name = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "ds", &millimeters, &name)) {
            throw Py::Exception();
        }
        const auto style = inchStyleNamed(name);
        if (!style) {
            throw Py::ValueError(std::string("no inch style named ") + name);
        }
        const auto text = inchText(millimeters, *style);
        return text ? Py::Object(Py::String(text->toStdString())) : Py::None();
    }

    Py::Object inchSteppedMethod(const Py::Tuple& args)
    {
        double millimeters = 0;
        char* name = nullptr;
        int steps = 0;
        if (!PyArg_ParseTuple(args.ptr(), "dsi", &millimeters, &name, &steps)) {
            throw Py::Exception();
        }
        const auto style = inchStyleNamed(name);
        if (!style) {
            throw Py::ValueError(std::string("no inch style named ") + name);
        }
        const auto stepped = inchStepped(millimeters, *style, steps);
        return stepped ? Py::Object(Py::Float(*stepped)) : Py::None();
    }

    Py::Object setField(const Py::Tuple& args)
    {
        char* name = nullptr;
        double value = 0.0;
        if (!PyArg_ParseTuple(args.ptr(), "sd", &name, &value)) {
            throw Py::Exception();
        }
        Gui::MainWindow* main = Gui::getMainWindow();
        for (auto* box : main->findChildren<Gui::QuantitySpinBox*>(QString::fromUtf8(name))) {
            if (!inUse(box)) {
                continue;
            }
            box->setValue(value);  // in the box's unit's base (mm for a length); the panel follows it
            return Py::True();
        }
        for (auto* box : main->findChildren<QSpinBox*>(QString::fromUtf8(name))) {  // a count
            if (!inUse(box)) {
                continue;
            }
            if (auto* unsignedBox = qobject_cast<Gui::UIntSpinBox*>(box)) {  // kept shifted inside Qt's box
                unsignedBox->setValue(static_cast<uint>(std::max(0L, std::lround(value))));
            }
            else {
                box->setValue(static_cast<int>(std::lround(value)));
            }
            return Py::True();
        }
        return Py::False();
    }

    Py::Object viewBoxes(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        Py::List shown;
        Gui::Document* doc = Gui::Application::Instance->activeDocument();
        auto* view = doc ? dynamic_cast<Gui::View3DInventor*>(doc->getActiveView()) : nullptr;
        if (!view) {
            return shown;
        }
        for (auto* box : view->findChildren<QAbstractSpinBox*>()) {
            if (box->isVisible()) {
                shown.append(Py::String(box->text().toStdString()));
            }
        }
        return shown;
    }

    Py::Object focusTree(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        // Gui::TreeWidget isn't exported: found by its class name.
        for (QTreeWidget* tree : Gui::getMainWindow()->findChildren<QTreeWidget*>()) {
            if (tree->inherits("Gui::TreeWidget") && tree->isVisible()) {
                const QList<QTreeWidgetItem*> picked = tree->selectedItems();
                if (!picked.isEmpty()) {  // current, as clicked: what F2 renames
                    tree->setCurrentItem(picked.front(), 0, QItemSelectionModel::NoUpdate);
                }
                tree->setFocus(Qt::MouseFocusReason);
                QTreeWidgetItem* current = tree->currentItem();
                return Py::String(current ? current->text(0).toStdString() : std::string());
            }
        }
        return Py::False();
    }

    Py::Object focusWidget(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        QWidget* target = keyTarget();
        if (!target) {
            return Py::None();
        }
        auto* spinBox = qobject_cast<QAbstractSpinBox*>(target);
        QWidget* view = Gui::getMainWindow()->activeWindow();
        const bool inView = spinBox && view && dynamic_cast<Gui::View3DInventor*>(view)
            && view->isAncestorOf(target);
        Py::Tuple result(3);
        result.setItem(0, Py::String(target->metaObject()->className()));
        result.setItem(1, Py::Boolean(inView));
        result.setItem(2, Py::String(spinBox ? spinBox->text().toStdString() : std::string()));
        return result;
    }

    Py::Object frontWindow(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        const Gui::MainWindow* main = Gui::getMainWindow();
        const QWidget* window = main ? main->activeWindow() : nullptr;
        if (!window) {
            return Py::String("");
        }
        return Py::String(window->windowTitle().remove(QStringLiteral("[*]")).toStdString());
    }

    Py::Object addCommands(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        Gui::CommandManager& commands = Gui::Application::Instance->commandManager();
        if (!commands.getCommandByName("Studio_Construction")) {
            commands.addCommand(new ConstructionCommand());
            commands.addCommandMode("ToggleConstruction", "Studio_Construction");
        }
        return Py::None();
    }

    Py::Object constructionMode(const Py::Tuple& args)
    {
        if (!PyArg_ParseTuple(args.ptr(), "")) {
            throw Py::Exception();
        }
        return Py::Boolean(ConstructionCommand::on);
    }

    Py::Object watchConstruction(const Py::Tuple& args)
    {
        PyObject* callback = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "O", &callback)) {
            throw Py::Exception();
        }
        if (callback != Py_None && !PyCallable_Check(callback)) {
            throw Py::TypeError("callback must be callable or None");
        }
        Py_XDECREF(ConstructionCommand::listener);
        ConstructionCommand::listener = nullptr;
        if (callback != Py_None) {
            Py_INCREF(callback);
            ConstructionCommand::listener = callback;
        }
        return Py::None();
    }

    Py::Object initializeWorkbench(const Py::Tuple& args)
    {
        char* name = nullptr;
        if (!PyArg_ParseTuple(args.ptr(), "s", &name)) {
            throw Py::Exception();
        }

        // The Python workbench handler, as FreeCAD keeps it (KeyError if unknown).
        Py::Module gui(PyImport_ImportModule("FreeCADGui"), true);
        Py::Tuple nameArg(1);
        nameArg.setItem(0, Py::String(name));
        Py::Object handler = Py::Callable(gui.getAttr("getWorkbench")).apply(nameArg);
        if (handler.hasAttr("__Workbench__")) {
            return Py::False();
        }

        try {
            Py::Tuple noArgs;
            std::string type = Py::String(Py::Callable(handler.getAttr("GetClassName")).apply(noArgs))
                                   .as_std_string("ascii");
            auto* manager = Gui::WorkbenchManager::instance();

            if (Base::Type::fromName(type.c_str())
                    .isDerivedFrom(Gui::PythonBaseWorkbench::getClassTypeId())) {
                Gui::Workbench* workbench = manager->createWorkbench(name, type);
                handler.setAttr("__Workbench__", Py::Object(workbench->getPyObject(), true));
            }

            Py::Callable(handler.getAttr("Initialize")).apply(noArgs);

            if (!handler.hasAttr("__Workbench__")) {
                // A C++ workbench: its type exists now that Initialize() loaded its module.
                Gui::Workbench* workbench = manager->createWorkbench(name, type);
                handler.setAttr("__Workbench__", Py::Object(workbench->getPyObject(), true));
            }
        }
        catch (const Base::Exception& e) {
            throw Py::RuntimeError(e.what());
        }
        return Py::True();
    }
};

}  // namespace StudioGui

PyMOD_INIT_FUNC(StudioGui)
{
    if (!Gui::Application::Instance) {
        PyErr_SetString(PyExc_ImportError, "Cannot load Gui module in console application.");
        PyMOD_Return(nullptr);
    }
    PyObject* module = Base::Interpreter().addModule(new StudioGui::Module);
    PyMOD_Return(module);
}
