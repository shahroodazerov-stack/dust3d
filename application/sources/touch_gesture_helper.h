#ifndef DUST3D_APPLICATION_TOUCH_GESTURE_HELPER_H_
#define DUST3D_APPLICATION_TOUCH_GESTURE_HELPER_H_

#include <QContextMenuEvent>
#include <QCoreApplication>
#include <QDateTime>
#include <QEvent>
#include <QHash>
#include <QList>
#include <QMouseEvent>
#include <QObject>
#include <QPoint>
#include <QPointF>
#include <QPointer>
#include <QTimer>
#include <QTouchEvent>
#include <QWheelEvent>
#include <QWidget>
#include <QtGlobal>
#include <algorithm>
#include <cmath>
#include <functional>

// Turns raw touch events on a widget into one-finger mouse-like gestures and two-finger
// camera gestures. It never interferes with normal mouse or keyboard events, so desktop
// behavior is unchanged; only QTouchEvent handling is consumed.
//
// One finger:
//   - A quick touch (no drag) delivers onPress(pos), onRelease(pos), then onTap(pos).
//     A second quick touch in time and place delivers onPress, onRelease and onDoubleTap(pos).
//   - Holding still for a while delivers onLongPress(pos) and ignores the rest of that touch.
//   - Dragging delivers onPress(pos) once the finger leaves the tap slop, then onMove(pos, delta)
//     for each update, then onRelease(pos).
//   - While a finger is down before dragging, onHover(pos) fires so hover/cursor previews follow it.
// Two fingers:
//   - Moving both fingers delivers onTwoFingerPan(delta, center) (delta of the finger midpoint).
//   - Pinching delivers onPinch(scaleFactor, center) (incremental, > 1 means fingers spread apart).
//   - Twisting delivers onTwoFingerRotate(angleDeltaDegrees, center) (> 0 is clockwise).
//   - Lifting down to one finger or ending delivers onTwoFingerEnd(); the remaining finger is
//     ignored until it lifts, so a pinch never turns into an accidental click.
class TouchGestureHelper : public QObject {
public:
    static constexpr int TapSlopPixels = 12;
    static constexpr int LongPressMilliseconds = 600;
    static constexpr qint64 DoubleTapIntervalMilliseconds = 380;

    explicit TouchGestureHelper(QWidget* target, QObject* parent = nullptr)
        : QObject(parent)
        , m_target(target)
    {
        m_longPressTimer = new QTimer(this);
        m_longPressTimer->setSingleShot(true);
        connect(m_longPressTimer, &QTimer::timeout, this, [this]() {
            handleLongPressTimeout();
        });
    }

    ~TouchGestureHelper() override
    {
        detach();
    }

    void attach()
    {
        if (!m_target || m_attached)
            return;
        m_target->setAttribute(Qt::WA_AcceptTouchEvents, true);
        m_target->installEventFilter(this);
        m_attached = true;
    }

    void detach()
    {
        if (!m_target || !m_attached)
            return;
        m_target->removeEventFilter(this);
        m_target->setAttribute(Qt::WA_AcceptTouchEvents, false);
        m_attached = false;
        resetState();
    }

    bool isAttached() const { return m_attached; }
    QWidget* target() const { return m_target.data(); }

    std::function<void(const QPoint& pos)> onHover;
    std::function<void(const QPoint& pos)> onPress;
    std::function<void(const QPoint& pos, const QPoint& delta)> onMove;
    std::function<void(const QPoint& pos)> onRelease;
    std::function<void(const QPoint& pos)> onTap;
    std::function<void(const QPoint& pos)> onDoubleTap;
    std::function<void(const QPoint& pos)> onLongPress;

    std::function<void(const QPoint& center)> onTwoFingerStart;
    std::function<void(const QPoint& delta, const QPoint& center)> onTwoFingerPan;
    std::function<void(float scaleFactor, const QPoint& center)> onPinch;
    std::function<void(float angleDeltaDegrees, const QPoint& center)> onTwoFingerRotate;
    std::function<void()> onTwoFingerEnd;

protected:
    bool eventFilter(QObject* watched, QEvent* event) override
    {
        if (watched != m_target || !m_attached)
            return false;
        switch (event->type()) {
        case QEvent::TouchBegin:
        case QEvent::TouchUpdate:
        case QEvent::TouchEnd:
        case QEvent::TouchCancel:
            handleTouch(static_cast<QTouchEvent*>(event));
            return true;
        default:
            return false;
        }
    }

private:
    enum class State {
        Idle,
        Single,
        Multi,
        Suppress
    };

    void resetState()
    {
        if (m_longPressTimer)
            m_longPressTimer->stop();
        m_points.clear();
        m_state = State::Idle;
        m_pressed = false;
        m_dragging = false;
        m_longPressFired = false;
        m_hasLastTap = false;
        m_twoPrevCenter = QPointF();
        m_twoPanAccumulator = QPointF();
        m_twoPrevDistance = 0.0;
        m_twoPrevAngle = 0.0;
    }

    static bool isReleasedTouchPoint(const QTouchEvent::TouchPoint& point)
    {
#if QT_VERSION >= QT_VERSION_CHECK(6, 0, 0)
        return point.state() == QEventPoint::State::Released;
#else
        return point.state() == Qt::TouchPointReleased;
#endif
    }

    static QPointF touchPointPosition(const QTouchEvent::TouchPoint& point)
    {
#if QT_VERSION >= QT_VERSION_CHECK(6, 0, 0)
        return point.position();
#else
        return point.pos();
#endif
    }

    QPointF firstTrackedPoint() const
    {
        QList<int> ids = m_points.keys();
        std::sort(ids.begin(), ids.end());
        return m_points.value(ids.first());
    }

    bool twoFingerPoints(QPointF* center, qreal* distance, qreal* angle) const
    {
        if (m_points.size() < 2)
            return false;
        QList<int> ids = m_points.keys();
        std::sort(ids.begin(), ids.end());
        const QPointF first = m_points.value(ids.at(0));
        const QPointF second = m_points.value(ids.at(1));
        *center = (first + second) / 2.0;
        const qreal dx = second.x() - first.x();
        const qreal dy = second.y() - first.y();
        *distance = std::hypot(dx, dy);
        const double pi = 3.14159265358979323846;
        *angle = std::atan2(dy, dx) * 180.0 / pi;
        return true;
    }

    void handleTouch(QTouchEvent* event)
    {
        const QEvent::Type type = event->type();
        if (type == QEvent::TouchCancel) {
            cancelActiveGesture();
            return;
        }
        if (type == QEvent::TouchBegin) {
            // A new gesture starts; recover even if a previous end was not delivered.
            m_longPressTimer->stop();
            m_points.clear();
            m_state = State::Idle;
            m_pressed = false;
            m_dragging = false;
            m_longPressFired = false;
        }

        for (const QTouchEvent::TouchPoint& point : event->points()) {
            if (isReleasedTouchPoint(point))
                m_points.remove(point.id());
            else
                m_points.insert(point.id(), touchPointPosition(point));
        }

        if (type == QEvent::TouchEnd) {
            finishTouch();
            m_points.clear();
            return;
        }

        if (type == QEvent::TouchBegin || m_state == State::Idle) {
            if (m_points.isEmpty())
                return;
            if (m_points.size() >= 2)
                beginMultiTouch();
            else
                beginSingleTouch();
            return;
        }

        if (m_state == State::Suppress) {
            if (m_points.isEmpty())
                m_state = State::Idle;
            return;
        }

        if (m_state == State::Single) {
            if (m_points.size() >= 2) {
                endSingleTouch(false);
                beginMultiTouch();
                return;
            }
            if (m_points.isEmpty()) {
                endSingleTouch(true);
                m_state = State::Idle;
                return;
            }
            updateSingleTouch();
            return;
        }

        if (m_state == State::Multi) {
            if (m_points.size() >= 2) {
                updateMultiTouch();
            } else if (m_points.size() == 1) {
                finishMultiTouch();
                m_state = State::Suppress;
            } else {
                finishMultiTouch();
                m_state = State::Idle;
            }
            return;
        }
    }

    void beginSingleTouch()
    {
        m_state = State::Single;
        m_pressed = false;
        m_dragging = false;
        m_longPressFired = false;
        const QPointF pos = firstTrackedPoint();
        m_pressPos = pos;
        m_lastPos = pos;
        if (onHover)
            onHover(pos.toPoint());
        m_longPressTimer->start(LongPressMilliseconds);
    }

    void updateSingleTouch()
    {
        const QPointF pos = firstTrackedPoint();
        if (!m_dragging) {
            if ((pos - m_pressPos).manhattanLength() <= TapSlopPixels) {
                m_lastPos = pos;
                if (onHover)
                    onHover(pos.toPoint());
                return;
            }
            m_dragging = true;
            m_longPressTimer->stop();
            m_lastPos = pos;
            m_pressed = true;
            if (onPress)
                onPress(pos.toPoint());
            return;
        }
        const QPointF delta = pos - m_lastPos;
        m_lastPos = pos;
        if (onMove)
            onMove(pos.toPoint(), delta.toPoint());
    }

    void endSingleTouch(bool allowTap)
    {
        m_longPressTimer->stop();
        if (m_state != State::Single)
            return;
        if (m_pressed) {
            m_pressed = false;
            if (onRelease)
                onRelease(m_lastPos.toPoint());
        } else if (allowTap && !m_longPressFired) {
            const QPoint pos = m_lastPos.toPoint();
            m_pressed = true;
            if (onPress)
                onPress(pos);
            m_pressed = false;
            if (onRelease)
                onRelease(pos);
            const qint64 now = QDateTime::currentMSecsSinceEpoch();
            const bool isDoubleTap = m_hasLastTap
                && (now - m_lastTapTime <= DoubleTapIntervalMilliseconds)
                && ((QPointF(pos) - m_lastTapPos).manhattanLength() <= TapSlopPixels * 3);
            if (isDoubleTap) {
                m_hasLastTap = false;
                if (onDoubleTap)
                    onDoubleTap(pos);
            } else {
                m_hasLastTap = true;
                m_lastTapTime = now;
                m_lastTapPos = QPointF(pos);
                if (onTap)
                    onTap(pos);
            }
        }
        m_dragging = false;
        m_longPressFired = false;
    }

    void beginMultiTouch()
    {
        m_state = State::Multi;
        m_pressed = false;
        m_dragging = false;
        m_longPressFired = false;
        m_hasLastTap = false;
        m_twoPanAccumulator = QPointF();
        QPointF center;
        qreal distance = 0.0;
        qreal angle = 0.0;
        if (twoFingerPoints(&center, &distance, &angle)) {
            m_twoPrevCenter = center;
            m_twoPrevDistance = distance;
            m_twoPrevAngle = angle;
            if (onTwoFingerStart)
                onTwoFingerStart(center.toPoint());
        }
    }

    void updateMultiTouch()
    {
        QPointF center;
        qreal distance = 0.0;
        qreal angle = 0.0;
        if (!twoFingerPoints(&center, &distance, &angle))
            return;
        m_twoPanAccumulator += center - m_twoPrevCenter;
        if (onTwoFingerPan) {
            const qreal px = m_twoPanAccumulator.x();
            const qreal py = m_twoPanAccumulator.y();
            if (std::abs(px) >= 1.0 || std::abs(py) >= 1.0) {
                const QPoint delta(qRound(px), qRound(py));
                if (!delta.isNull()) {
                    m_twoPanAccumulator -= QPointF(delta);
                    onTwoFingerPan(delta, center.toPoint());
                }
            }
        }
        if (onPinch && m_twoPrevDistance > 1.0 && distance > 1.0) {
            const float scaleFactor = static_cast<float>(distance / m_twoPrevDistance);
            if (std::abs(scaleFactor - 1.0f) > 0.002f)
                onPinch(scaleFactor, center.toPoint());
        }
        if (onTwoFingerRotate) {
            qreal angleDelta = angle - m_twoPrevAngle;
            while (angleDelta > 180.0)
                angleDelta -= 360.0;
            while (angleDelta < -180.0)
                angleDelta += 360.0;
            if (std::abs(angleDelta) > 0.25)
                onTwoFingerRotate(static_cast<float>(angleDelta), center.toPoint());
        }
        m_twoPrevCenter = center;
        m_twoPrevDistance = distance;
        m_twoPrevAngle = angle;
    }

    void finishMultiTouch()
    {
        m_twoPrevDistance = 0.0;
        m_twoPanAccumulator = QPointF();
        if (onTwoFingerEnd)
            onTwoFingerEnd();
    }

    void finishTouch()
    {
        m_longPressTimer->stop();
        if (m_state == State::Single) {
            endSingleTouch(true);
        } else if (m_state == State::Multi) {
            finishMultiTouch();
        }
        m_state = State::Idle;
        m_pressed = false;
        m_dragging = false;
        m_longPressFired = false;
    }

    void cancelActiveGesture()
    {
        m_longPressTimer->stop();
        if (m_state == State::Single)
            endSingleTouch(false);
        else if (m_state == State::Multi)
            finishMultiTouch();
        m_state = State::Idle;
        m_pressed = false;
        m_dragging = false;
        m_longPressFired = false;
        m_points.clear();
    }

    void handleLongPressTimeout()
    {
        if (m_state != State::Single || m_dragging || m_pressed || m_longPressFired)
            return;
        m_longPressFired = true;
        m_hasLastTap = false;
        m_state = State::Suppress;
        if (onLongPress)
            onLongPress(m_lastPos.toPoint());
    }

    QPointer<QWidget> m_target;
    bool m_attached = false;
    QTimer* m_longPressTimer = nullptr;
    State m_state = State::Idle;
    QHash<int, QPointF> m_points;
    QPointF m_pressPos;
    QPointF m_lastPos;
    bool m_pressed = false;
    bool m_dragging = false;
    bool m_longPressFired = false;
    qint64 m_lastTapTime = 0;
    QPointF m_lastTapPos;
    bool m_hasLastTap = false;
    QPointF m_twoPrevCenter;
    QPointF m_twoPanAccumulator;
    qreal m_twoPrevDistance = 0.0;
    qreal m_twoPrevAngle = 0.0;
};

namespace TouchGestureUtil {

inline void sendMouseEvent(QWidget* receiver, QWidget* coordinateWidget, QEvent::Type type,
    const QPoint& pos, Qt::MouseButton button, Qt::MouseButtons buttons)
{
    if (!receiver || !coordinateWidget)
        return;
    const QPointF localPos(receiver == coordinateWidget ? pos : receiver->mapFrom(coordinateWidget, pos));
    const QPointF globalPos(coordinateWidget->mapToGlobal(pos));
    QWidget* window = receiver->window();
    const QPointF scenePos(window ? QPointF(coordinateWidget->mapTo(window, pos)) : localPos);
    QMouseEvent event(type, localPos, scenePos, globalPos, button, buttons, Qt::NoModifier);
    QCoreApplication::sendEvent(receiver, &event);
}

inline void sendWheelEvent(QWidget* receiver, QWidget* coordinateWidget, const QPoint& pos, int angleDeltaY)
{
    if (!receiver || !coordinateWidget)
        return;
    QWheelEvent event(QPointF(pos), QPointF(coordinateWidget->mapToGlobal(pos)), QPoint(), QPoint(0, angleDeltaY),
        Qt::NoButton, Qt::NoModifier, Qt::NoScrollPhase, false);
    QCoreApplication::sendEvent(receiver, &event);
}

inline void sendContextMenuEvent(QWidget* receiver, QWidget* coordinateWidget, const QPoint& pos)
{
    if (!receiver || !coordinateWidget)
        return;
    QContextMenuEvent event(QContextMenuEvent::Mouse, pos, coordinateWidget->mapToGlobal(pos));
    QCoreApplication::sendEvent(receiver, &event);
}

} // namespace TouchGestureUtil

#endif
