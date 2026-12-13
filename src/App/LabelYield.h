// SPDX-License-Identifier: LGPL-2.1-or-later
//
// A&B CAD core patch (docs/CORE_PATCHES.md): a label held by another object may go to the one renamed.

#pragma once

#include <functional>

#include <FCGlobal.h>

namespace App
{

class DocumentObject;

/**
 * @brief Asked when an object is given a label another object of the document holds.
 *
 * Without duplicate labels, the object being renamed (the claimant) gets a numbered label
 * ("Head001"). If this test says the holder gives its label up, the holder takes the numbered
 * label instead and the claimant gets the one asked for. A&B CAD's Studio uses it so a name the
 * user types wins over one made for a feature inside a library part (docs/CORE_PATCHES.md).
 * No test is set by default.
 */
using LabelYieldTest =
    std::function<bool(const DocumentObject& holder, const DocumentObject& claimant)>;

/// Set the test (an empty one: none, the claimant is numbered).
AppExport void setLabelYieldTest(LabelYieldTest test);
/// The test set, empty if none.
AppExport const LabelYieldTest& labelYieldTest();

/// While one lives, the test isn't asked: a new object's first label (Document::_addObject) is
/// not a rename, and takes no label from another object.
class AppExport LabelYieldPause
{
public:
    LabelYieldPause();
    ~LabelYieldPause();
    LabelYieldPause(const LabelYieldPause&) = delete;
    LabelYieldPause& operator=(const LabelYieldPause&) = delete;
};
/// Whether a LabelYieldPause lives.
AppExport bool labelYieldPaused();

}  // namespace App
