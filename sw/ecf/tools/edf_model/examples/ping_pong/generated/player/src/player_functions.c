/*******************************************************************************
 * @brief User functions of the ping pong example player.
 *
 * Implements the functions referenced by the player model and declared in
 * the generated player_functions.h header.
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
#include "player_functions.h"
#include "player.h"
#include "events.h"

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

/* -----------------------------------------------------------------------------
 * Private function definitions
 * -------------------------------------------------------------------------- */

/*******************************************************************************
 * PUBLIC FUNCTIONS
 ******************************************************************************/

void playerFunctions_prepare(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerFunctions_startPlaying(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerFunctions_stopPlaying(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerFunctions_startServing(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerFunctions_stopServing(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerFunctions_startRallying(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerFunctions_stopRallying(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerFunctions_startResting(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerFunctions_stopResting(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerFunctions_startStretching(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerFunctions_toggleReady(player_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  me->ready = !me->ready;
}

void playerFunctions_addPoint(player_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EAF_ASSERT(e != NULL);

  me->score++;
  if (e->sig == EVENTS_SWAP_SIG)
  {
    me->score = (uint8_t)(me->score + ((const events_swapEvent_t*)e)->points);
  }
}

void playerFunctions_sendPing(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);

  EDF_activeObject_publish(&events_pingEvent);
}

bool playerFunctions_isReady(player_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  return me->ready;
}

bool playerFunctions_isScoreEven(player_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  return (me->score % 2U) == 0U;
}
