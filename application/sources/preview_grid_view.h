#ifndef DUST3D_APPLICATION_PREVIEW_GRID_VIEW_H_
#define DUST3D_APPLICATION_PREVIEW_GRID_VIEW_H_

#include <QListView>
#include <QPoint>

class TouchGestureHelper;

class PreviewGridView : public QListView {
    Q_OBJECT
public:
    PreviewGridView(QWidget* parent = nullptr);

protected:
    // Touch equivalents of the item view mouse interactions. Mouse and keyboard input
    // still goes through the regular QListView event handlers.
    virtual void handleTouchTap(const QPoint& pos);
    virtual void handleTouchDoubleTap(const QPoint& pos);
    virtual bool handleTouchLongPress(const QPoint& pos);
    virtual void scrollByTouch(const QPoint& delta);

private:
    TouchGestureHelper* m_touchGestureHelper = nullptr;
};

#endif
