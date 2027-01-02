/*******************************************************************************
 * @brief Activities of the ping pong example player.
 *
 * Implements the activities of the player model and declared in
 * the generated player_activities.h header.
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
#include "player_activities.h"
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

void playerActivities_prepare(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerActivities_startPlaying(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerActivities_stopPlaying(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerActivities_startServing(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerActivities_stopServing(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerActivities_startRallying(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerActivities_stopRallying(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerActivities_startResting(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerActivities_stopResting(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerActivities_startStretching(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);
}

void playerActivities_toggleReady(player_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  me->ready = !me->ready;
}

void playerActivities_addPoint(player_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EAF_ASSERT(e != NULL);

  me->score++;
  if (e->sig == EVENTS_SWAP_SIG)
  {
    me->score = (uint8_t)(me->score + ((const events_swapEvent_t*)e)->points);
  }
}

void playerActivities_sendPing(player_t* me, const EDF_event_t* e)
{
  EMF_UTILS_UNUSED_PARAM(me);
  EMF_UTILS_UNUSED_PARAM(e);

  EDF_activeObject_publish(&events_pingEvent);
}

bool playerActivities_isReady(player_t* me, const EDF_event_t* e)
{
  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  return me->ready;
}

bool playerActivities_checkScore(player_t* me, const EDF_event_t* e)
{
  bool is_even;

  EAF_ASSERT(me != NULL);
  EMF_UTILS_UNUSED_PARAM(e);

  is_even = (me->score % 2U) == 0U;
  if (!is_even)
  {
    me->score++;  // Bonus point.
  }

  return is_even;
}
