#include "preview_grid_view.h"
#include "theme.h"
#include "touch_gesture_helper.h"
#include <QScrollBar>

PreviewGridView::PreviewGridView(QWidget* parent)
    : QListView(parent)
{
    QPalette viewPalette = palette();
    viewPalette.setColor(QPalette::Window, Qt::transparent);
    viewPalette.setColor(QPalette::Base, Qt::transparent);
    setPalette(viewPalette);

    auto borderSize = Theme::previewIconBorderSize;
    auto margin = Theme::previewIconMargin;
    auto borderRadius = Theme::previewIconBorderRadius;
    setStyleSheet(
        "QListView::item {border:" + QString::number(borderSize) + "px solid transparent; margin:" + QString::number(margin) + "px; background-color: " + Theme::gray.name() + "; border-radius: " + QString::number(borderRadius) + ";}" + "QListView::item:selected {border-color: " + Theme::red.name() + ";}");
    setViewMode(QListView::IconMode);
    setGridSize(QSize(Theme::partPreviewImageSize, Theme::partPreviewImageSize));
    setMovement(QListView::Free);
    setFlow(QListView::LeftToRight);
    setSelectionMode(QAbstractItemView::ExtendedSelection);
    setResizeMode(QListView::Adjust);

    // Touch: drag scrolls the grid, tap selects an item, double tap opens it through the
    // regular doubleClicked signal, and long press offers the item menu. Mouse behavior
    // is untouched because only touch events are consumed by the helper.
    setVerticalScrollMode(QAbstractItemView::ScrollPerPixel);
    setHorizontalScrollMode(QAbstractItemView::ScrollPerPixel);
    viewport()->ungrabGesture(Qt::PanGesture);
    m_touchGestureHelper = new TouchGestureHelper(viewport(), this);
    m_touchGestureHelper->attach();
    m_touchGestureHelper->onMove = [this](const QPoint& pos, const QPoint& delta) {
        Q_UNUSED(pos);
        scrollByTouch(delta);
    };
    m_touchGestureHelper->onTap = [this](const QPoint& pos) {
        handleTouchTap(pos);
    };
    m_touchGestureHelper->onDoubleTap = [this](const QPoint& pos) {
        handleTouchDoubleTap(pos);
    };
    m_touchGestureHelper->onLongPress = [this](const QPoint& pos) {
        handleTouchLongPress(pos);
    };
}

void PreviewGridView::handleTouchTap(const QPoint& pos)
{
    TouchGestureUtil::sendMouseEvent(viewport(), viewport(), QEvent::MouseButtonPress, pos, Qt::LeftButton, Qt::LeftButton);
    TouchGestureUtil::sendMouseEvent(viewport(), viewport(), QEvent::MouseButtonRelease, pos, Qt::LeftButton, Qt::NoButton);
}

void PreviewGridView::handleTouchDoubleTap(const QPoint& pos)
{
    // QAbstractItemView::mouseDoubleClickEvent expects the item to have been pressed first
    // (it compares the index with the last pressed index), so replay press, double click, release.
    TouchGestureUtil::sendMouseEvent(viewport(), viewport(), QEvent::MouseButtonPress, pos, Qt::LeftButton, Qt::LeftButton);
    TouchGestureUtil::sendMouseEvent(viewport(), viewport(), QEvent::MouseButtonDblClick, pos, Qt::LeftButton, Qt::LeftButton);
    TouchGestureUtil::sendMouseEvent(viewport(), viewport(), QEvent::MouseButtonRelease, pos, Qt::LeftButton, Qt::NoButton);
}

bool PreviewGridView::handleTouchLongPress(const QPoint& pos)
{
    TouchGestureUtil::sendContextMenuEvent(viewport(), viewport(), pos);
    return true;
}

void PreviewGridView::scrollByTouch(const QPoint& delta)
{
    if (QScrollBar* scrollBar = verticalScrollBar())
        scrollBar->setValue(scrollBar->value() - delta.y());
    if (QScrollBar* scrollBar = horizontalScrollBar())
        scrollBar->setValue(scrollBar->value() - delta.x());
}
