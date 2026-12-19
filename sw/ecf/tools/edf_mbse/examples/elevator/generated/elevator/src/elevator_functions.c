/*******************************************************************************
 * @brief User functions of the elevator example.
 *
 * Implements the functions referenced by the elevator model and declared in
 * the generated elevator_functions.h header.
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
#include <stdbool.h>
#include <stdint.h>

/* -----------------------------------------------------------------------------
 * External library headers
 * -------------------------------------------------------------------------- */
#include "eaf.h"
#include "edf.h"
#include "emf.h"

/* -----------------------------------------------------------------------------
 * Project-specific headers
 * -------------------------------------------------------------------------- */
#include "elevator_functions.h"
#include "elevator.h"
#include "events.h"
#include "elevator_types.h"

/*******************************************************************************
 * PRIVATE MACROS
 ******************************************************************************/

/*******************************************************************************
 * PRIVATE TYPEDEFS
 ******************************************************************************/

/*******************************************************************************
 * PRIVATE VARIABLES
 ******************************************************************************/

EAF_DEFINE_THIS_FILE(__FILE__);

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
 * @brief Gets the floor carried by a floor request event.
 *
 * @param[in] e Pointer to a request_elevator or select_destination event.
 * @return Requested floor.
 */
static uint8_t getRequestedFloor(const EDF_event_t* e);

/* -----------------------------------------------------------------------------
 * Private function definitions
 * -------------------------------------------------------------------------- */

static uint8_t getRequestedFloor(const EDF_event_t* e)
{
  uint8_t floor;

  EAF_ASSERT(e != NULL);

  if (e->sig == EVENTS_REQUEST_ELEVATOR_SIG)
  {
    floor = ((const events_requestElevatorEvent_t*)e)->floor;
  }
  else
  {
    EAF_ASSERT(e->sig == EVENTS_SELECT_DESTINATION_SIG);
    floor = ((const events_selectDestinationEvent_t*)e)->floor;
  }

  return floor;
}

/*******************************************************************************
 * PUBLIC FUNCTIONS
 ******************************************************************************/

bool elevatorFunctions_requestedFloorIsCurrent(elevator_t* me,
                                               const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);

  return getRequestedFloor(e) == me->current_floor;
}

void elevatorFunctions_capturePickupFloor(elevator_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);

  me->pickup_floor = getRequestedFloor(e);
  me->target_floor = me->pickup_floor;
}

void elevatorFunctions_captureDestinationFloor(elevator_t* me,
                                               const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);

  me->destination_floor = getRequestedFloor(e);
  me->target_floor = me->destination_floor;
}

void elevatorFunctions_setPickupPhase(elevator_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  me->service_phase = ELEVATOR_TYPES_SERVICE_PHASE_PICKUP;
}

void elevatorFunctions_setDeliveryPhase(elevator_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  me->service_phase = ELEVATOR_TYPES_SERVICE_PHASE_DELIVERY;
}

bool elevatorFunctions_isPickupPhase(elevator_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  return me->service_phase == ELEVATOR_TYPES_SERVICE_PHASE_PICKUP;
}

void elevatorFunctions_publishTripReady(elevator_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);

  EDF_activeObject_publish(&events_tripReadyEvent);
}

void elevatorFunctions_publishArrived(elevator_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);

  EDF_activeObject_publish(&events_arrivedEvent);
}

void elevatorFunctions_publishDoorResult(elevator_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  if (me->doorway_clear)
  {
    EDF_activeObject_publish(&events_doorsReadyEvent);
  }
  else
  {
    EDF_activeObject_publish(&events_doorwayBlockedEvent);
  }
}

bool elevatorFunctions_targetIsAboveCurrent(elevator_t* me,
                                            const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  return me->target_floor > me->current_floor;
}

void elevatorFunctions_setDirectionUp(elevator_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  me->direction = ELEVATOR_TYPES_DIRECTION_UP;
}

void elevatorFunctions_setDirectionDown(elevator_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  me->direction = ELEVATOR_TYPES_DIRECTION_DOWN;
}

bool elevatorFunctions_isEmergencyActive(elevator_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  return me->emergency_active;
}

void elevatorFunctions_moveToTargetFloor(elevator_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  me->current_floor = me->target_floor;
}

bool elevatorFunctions_isDoorwayClear(elevator_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  return me->doorway_clear;
}

void elevatorFunctions_openDoors(elevator_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  me->doors_open = true;
}

void elevatorFunctions_closeDoors(elevator_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  me->doors_open = false;
}

void elevatorFunctions_activateEmergency(elevator_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  me->emergency_active = true;
}

void elevatorFunctions_clearEmergency(elevator_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  me->emergency_active = false;
}
