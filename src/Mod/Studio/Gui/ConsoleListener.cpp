// SPDX-License-Identifier: LGPL-2.1-or-later
//
// FreeCAD's warnings and errors, for the journal (the user, 2026-12-09: "log what I do in the cad software so if
// something goes wrong you can better help fix it"). FreeCAD shows them in its report view and its notification
// area and keeps none: a Base::ILogger hears each one (a Python traceback too: FreeCAD sends Python's error output
// to its console) and hands it to Python on the main thread, after the message: a message can come from another
// thread, or from inside Python, and the callback's own failure isn't printed (it would come back here).

#include "ConsoleListener.h"

#include <string>

#include <QCoreApplication>
#include <QMetaObject>

#include <Base/Console.h>
#include <Base/Interpreter.h>

namespace StudioGui
{
namespace
{
PyObject* consoleCallback = nullptr;  // kept for the app's life: no decref without the GIL at exit

void tell(const std::string& kind, const std::string& source, const std::string& text)
{
    if (consoleCallback == nullptr) {
        return;
    }
    Base::PyGILStateLocker lock;
    PyObject* result = PyObject_CallFunction(
        consoleCallback,
        "sss",
        kind.c_str(),
        source.c_str(),
        text.c_str()
    );
    if (result == nullptr) {
        PyErr_Clear();  // printed, it would come back as an error, and fail again
    }
    else {
        Py_DECREF(result);
    }
}

class ConsoleListener: public Base::ILogger
{
public:
    ConsoleListener()
    {
        bLog = false;
        bMsg = false;
        bNotification = false;
    }

    void sendLog(
        const std::string& source,
        const std::string& text,
        Base::LogStyle level,
        Base::IntendedRecipient /*recipient*/,
        Base::ContentType /*content*/
    ) override
    {
        const char* kind = level == Base::LogStyle::Warning ? "warning"
            : level == Base::LogStyle::Error                ? "error"
            : level == Base::LogStyle::Critical             ? "critical"
                                                            : nullptr;
        if (kind == nullptr || QCoreApplication::instance() == nullptr) {
            return;
        }
        std::string k(kind);
        QMetaObject::invokeMethod(
            QCoreApplication::instance(),
            [k, source, text] { tell(k, source, text); },
            Qt::QueuedConnection
        );
    }

    const char* name() override
    {
        return "StudioJournal";
    }
};
}  // namespace

void listenToConsole(PyObject* callback)
{
    static ConsoleListener* listener = nullptr;  // attached once, for the app's life
    Py_XINCREF(callback);
    consoleCallback = callback;
    if (listener == nullptr) {
        listener = new ConsoleListener();
        Base::Console().attachObserver(listener);
    }
}

}  // namespace StudioGui
