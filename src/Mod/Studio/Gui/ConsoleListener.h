// SPDX-License-Identifier: LGPL-2.1-or-later
//
// FreeCAD's warnings and errors, for the journal (studio.shell.journal); see ConsoleListener.cpp.

#pragma once

struct _object;
using PyObject = _object;

namespace StudioGui
{

/// Calls `callback(kind, source, text)` ("warning", "error" or "critical") for each warning and error FreeCAD's
/// console gets, on the main thread, after the message (kept for the app's life; the one before is replaced).
void listenToConsole(PyObject* callback);

}  // namespace StudioGui
