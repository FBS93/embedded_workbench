/*******************************************************************************
 * @brief Test of the EDF Model code generator with the elevator example.
 *
 * @copyright
 * Copyright (c) 2026 FBS93.
 * See the LICENSE file of this project for license details.
 * This notice shall be retained in all copies or substantial portions
 * of the software.
 *
 * @warning
 * This software is provided "as is", without any express or implied warranty.
 * The user assumes all responsibility for its use and any consequences.
 ******************************************************************************/

/*******************************************************************************
 * INCLUDES
 ******************************************************************************/

/* -----------------------------------------------------------------------------
 * System library headers
 * -------------------------------------------------------------------------- */
#include <stdint.h>

/* -----------------------------------------------------------------------------
 * External library headers
 * -------------------------------------------------------------------------- */
#include "edf.h"
#include "edf_test.h"
#include "emf.h"

/* -----------------------------------------------------------------------------
 * Project-specific headers
 * -------------------------------------------------------------------------- */
#include "elevator.h"
#include "events.h"
#include "elevator_types.h"

/*******************************************************************************
 * PRIVATE MACROS
 ******************************************************************************/

/**
 * @brief Priority of the elevator active object.
 */
#define ELEVATOR_PRIO 2U

/**
 * @brief Length of the elevator event queue.
 */
#define ELEVATOR_QUEUE_LEN 4U

/**
 * @brief Number of blocks of the mutable event pool.
 */
#define POOL_BLOCKS 2U

/**
 * @brief Size of the largest mutable event.
 */
#define MAX_EVENT_SIZE sizeof(events_requestElevatorEvent_t)

/*******************************************************************************
 * PRIVATE TYPEDEFS
 ******************************************************************************/

/*******************************************************************************
 * PRIVATE VARIABLES
 ******************************************************************************/

/**
 * @brief Publish-subscribe subscriber list.
 */
static EDF_activeObject_bitmask_t subscriberList[EVENTS_LAST_SIG];

/**
 * @brief Elevator event queue storage.
 */
static EDF_event_ptr elevatorQueueStorage[ELEVATOR_QUEUE_LEN];

/**
 * @brief Mutable event pool storage.
 */
static EMF_UTILS_MEM_ALIGNED_SLOT(MAX_EVENT_SIZE) poolStorage[POOL_BLOCKS];

/**
 * @brief Elevator active object under test.
 */
static elevator_t elevator;

/*******************************************************************************
 * PUBLIC VARIABLES
 ******************************************************************************/

/*******************************************************************************
 * PRIVATE FUNCTIONS
 ******************************************************************************/

/* -----------------------------------------------------------------------------
 * Private function declarations
 * -------------------------------------------------------------------------- */

/**
 * @brief Publishes a floor request event.
 *
 * @param[in] sig Signal of a request_elevator or select_destination event.
 * @param[in] floor Requested floor.
 */
static void publishFloorRequest(events_signal_t sig, uint8_t floor);

/* -----------------------------------------------------------------------------
 * Private function definitions
 * -------------------------------------------------------------------------- */

static void publishFloorRequest(events_signal_t sig, uint8_t floor)
{
  events_requestElevatorEvent_t* e;

  e =
    (events_requestElevatorEvent_t*)EDF_event_initMutable(sizeof(*e), (int)sig);
  e->floor = floor;

  EDF_activeObject_publish(&e->super);
}

/*******************************************************************************
 * PUBLIC FUNCTIONS
 ******************************************************************************/

EDF_TEST_SUITE_NAME(test_codegen)

EDF_TEST_EVENT_BUFF(8U)

void EDFTest_onInit(void)
{
  EDF_init();
  EDF_activeObject_pubSubInit(subscriberList,
                              (EDF_event_signal_t)EVENTS_LAST_SIG);
  EDF_pool_init(poolStorage,
                sizeof(poolStorage),
                (EDF_pool_blockSize_t)sizeof(poolStorage[0]));

  elevator_init(&elevator,
                ELEVATOR_PRIO,
                elevatorQueueStorage,
                ELEVATOR_QUEUE_LEN,
                NULL,
                0U);
}

EDF_TEST_CASE(pickup, EVENTS_DOORS_READY_SIG)
EDF_TEST_CASE_INIT(pickup)
{
  publishFloorRequest(EVENTS_REQUEST_ELEVATOR_SIG, 3U);
}
EDF_TEST_CASE_VERIFY(pickup, e)
{
  EMF_UTILS_UNUSED_PARAM(e);

  EDF_TEST_VERIFY(elevator.current_floor == 3U);
  EDF_TEST_VERIFY(elevator.direction == ELEVATOR_TYPES_DIRECTION_UP);
  EDF_TEST_VERIFY(elevator.service_phase ==
                  ELEVATOR_TYPES_SERVICE_PHASE_PICKUP);
  EDF_TEST_VERIFY(elevator.door_cycles == 1U);
}

EDF_TEST_CASE(delivery, EVENTS_DOORS_READY_SIG)
EDF_TEST_CASE_INIT(delivery)
{
  publishFloorRequest(EVENTS_SELECT_DESTINATION_SIG, 1U);
}
EDF_TEST_CASE_VERIFY(delivery, e)
{
  EMF_UTILS_UNUSED_PARAM(e);

  EDF_TEST_VERIFY(elevator.current_floor == 1U);
  EDF_TEST_VERIFY(elevator.direction == ELEVATOR_TYPES_DIRECTION_DOWN);
  EDF_TEST_VERIFY(elevator.service_phase ==
                  ELEVATOR_TYPES_SERVICE_PHASE_DELIVERY);
}

EDF_TEST_CASE(emergency_stop, EVENTS_EMERGENCY_STOP_SIG)
EDF_TEST_CASE_INIT(emergency_stop)
{
  EDF_activeObject_publish(&events_emergencyStopEvent);
}
EDF_TEST_CASE_VERIFY(emergency_stop, e)
{
  EMF_UTILS_UNUSED_PARAM(e);

  EDF_TEST_VERIFY(elevator.emergency_active);
}

EDF_TEST_CASE(request_ignored_in_emergency, EVENTS_REQUEST_ELEVATOR_SIG)
EDF_TEST_CASE_INIT(request_ignored_in_emergency)
{
  publishFloorRequest(EVENTS_REQUEST_ELEVATOR_SIG, 5U);
}
EDF_TEST_CASE_VERIFY(request_ignored_in_emergency, e)
{
  EMF_UTILS_UNUSED_PARAM(e);

  EDF_TEST_VERIFY(elevator.current_floor == 1U);
  EDF_TEST_VERIFY(elevator.pickup_floor == 3U);
}

EDF_TEST_CASE(reset_emergency, EVENTS_RESET_SIG)
EDF_TEST_CASE_INIT(reset_emergency)
{
  EDF_activeObject_publish(&events_resetEvent);
}
EDF_TEST_CASE_VERIFY(reset_emergency, e)
{
  EMF_UTILS_UNUSED_PARAM(e);

  EDF_TEST_VERIFY(!elevator.emergency_active);
}

EDF_TEST_CASE(doorway_changed, EVENTS_DOORWAY_CHANGED_SIG)
EDF_TEST_CASE_INIT(doorway_changed)
{
  events_doorwayChangedEvent_t* e;

  e = (events_doorwayChangedEvent_t*)EDF_event_initMutable(
    sizeof(*e), EVENTS_DOORWAY_CHANGED_SIG);
  e->clear = false;

  EDF_activeObject_publish(&e->super);
}
EDF_TEST_CASE_VERIFY(doorway_changed, e)
{
  EMF_UTILS_UNUSED_PARAM(e);

  EDF_TEST_VERIFY(!elevator.doorway_clear);
}

EDF_TEST_CASE(doorway_blocked, EVENTS_DOORWAY_BLOCKED_SIG)
EDF_TEST_CASE_INIT(doorway_blocked)
{
  publishFloorRequest(EVENTS_REQUEST_ELEVATOR_SIG, 4U);
}
EDF_TEST_CASE_VERIFY(doorway_blocked, e)
{
  EMF_UTILS_UNUSED_PARAM(e);

  EDF_TEST_VERIFY(elevator.current_floor == 4U);
  EDF_TEST_VERIFY(elevator.door_cycles == 2U);
}

EDF_TEST_SUITE(EDF_TEST_RUN(pickup),
               EDF_TEST_RUN(delivery),
               EDF_TEST_RUN(emergency_stop),
               EDF_TEST_RUN(request_ignored_in_emergency),
               EDF_TEST_RUN(reset_emergency),
               EDF_TEST_RUN(doorway_changed),
               EDF_TEST_RUN(doorway_blocked))
