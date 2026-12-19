/*******************************************************************************
 * @brief User types of the elevator example.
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

#ifndef ELEVATOR_TYPES_H
#define ELEVATOR_TYPES_H

/*******************************************************************************
 * INCLUDES
 ******************************************************************************/

/* -----------------------------------------------------------------------------
 * System library headers
 * -------------------------------------------------------------------------- */

/* -----------------------------------------------------------------------------
 * External library headers
 * -------------------------------------------------------------------------- */

/* -----------------------------------------------------------------------------
 * Project-specific headers
 * -------------------------------------------------------------------------- */

/*******************************************************************************
 * PUBLIC MACROS
 ******************************************************************************/

/*******************************************************************************
 * PUBLIC TYPEDEFS
 ******************************************************************************/

/**
 * @brief Travel direction of the elevator car.
 */
typedef enum
{
  ELEVATOR_TYPES_DIRECTION_UP,   //!< Travelling upwards.
  ELEVATOR_TYPES_DIRECTION_DOWN  //!< Travelling downwards.
} elevatorTypes_direction_t;

/**
 * @brief Phase of the current service cycle.
 */
typedef enum
{
  ELEVATOR_TYPES_SERVICE_PHASE_PICKUP,   //!< Going to the pickup floor.
  ELEVATOR_TYPES_SERVICE_PHASE_DELIVERY  //!< Going to the destination floor.
} elevatorTypes_servicePhase_t;

/*******************************************************************************
 * PUBLIC VARIABLES
 ******************************************************************************/

/*******************************************************************************
 * PUBLIC FUNCTIONS
 ******************************************************************************/

#endif /* ELEVATOR_TYPES_H */
