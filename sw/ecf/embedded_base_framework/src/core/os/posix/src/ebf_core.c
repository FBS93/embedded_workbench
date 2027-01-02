/*******************************************************************************
 * @brief Core/port-specific base implementation.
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
#include <stdbool.h>
#include <stddef.h>
#include <pthread.h>
#include <stdio.h>
#include <unistd.h>

/* -----------------------------------------------------------------------------
 * External library headers
 * -------------------------------------------------------------------------- */

/* -----------------------------------------------------------------------------
 * Project-specific headers
 * -------------------------------------------------------------------------- */
#include "ebf_core.h"
#include "ebf.h"
#include "eaf.h"
#include "emf.h"

/*******************************************************************************
 * PRIVATE MACROS
 ******************************************************************************/

/**
 * @brief Maximum length of the data passed to the standard input listener.
 */
#define STDIN_BUFFER_SIZE 256U

/*******************************************************************************
 * PRIVATE TYPEDEFS
 ******************************************************************************/

/*******************************************************************************
 * PRIVATE VARIABLES
 ******************************************************************************/

/**
 * @brief Define static file name string for asserts.
 */
EAF_DEFINE_THIS_FILE(__FILE__);

/**
 * @brief Registered standard input listener.
 */
static EBF_stdin_t stdinListener;

/*******************************************************************************
 * PUBLIC VARIABLES
 ******************************************************************************/

/**
 * @todo If an init function is added to this module, move initialization there.
 */
pthread_mutex_t EBF_critSecMutex = PTHREAD_MUTEX_INITIALIZER;

/**
 * @todo If an init function is added to this module, move initialization there.
 */
_Thread_local int8_t EBF_critSecNestCnt = 0;

/*******************************************************************************
 * PRIVATE FUNCTIONS
 ******************************************************************************/

/* -----------------------------------------------------------------------------
 * Private function declarations
 * -------------------------------------------------------------------------- */

/**
 * @brief Thread passing the standard input to the registered listener.
 *
 * Ends when the standard input is closed.
 *
 * @param[in] arg Unused.
 * @return Always NULL.
 */
static void* stdinThread(void* arg);

/* -----------------------------------------------------------------------------
 * Private function definitions
 * -------------------------------------------------------------------------- */

static void* stdinThread(void* arg)
{
  uint8_t buffer[STDIN_BUFFER_SIZE];
  ssize_t length;
  EBF_stdin_t listener;

  EMF_UTILS_UNUSED_PARAM(arg);

  do
  {
    length = read(STDIN_FILENO, buffer, sizeof(buffer));
    if (length > 0)
    {
      EBF_CRITICAL_SECTION_ENTRY();
      listener = stdinListener;
      EBF_CRITICAL_SECTION_EXIT();

      listener(buffer, (uint16_t)length);
    }
  } while (length > 0);

  return NULL;
}

/*******************************************************************************
 * PUBLIC FUNCTIONS
 ******************************************************************************/

EBF_WEAK void EBF_setStdinListener(EBF_stdin_t listener)
{
  pthread_t thread;
  bool is_first;
  int error;

  EAF_ASSERT(listener != NULL);

  EBF_CRITICAL_SECTION_ENTRY();
  is_first = (stdinListener == NULL);
  stdinListener = listener;
  EBF_CRITICAL_SECTION_EXIT();

  // The thread is started once and uses the last registered listener.
  if (is_first)
  {
    error = pthread_create(&thread, NULL, stdinThread, NULL);
    EAF_ASSERT(error == 0);
    error = pthread_detach(thread);
    EAF_ASSERT(error == 0);
  }
}

EBF_WEAK bool EBF_stdoutWrite(const uint8_t* data, uint16_t len)
{
  size_t written;
  int flushResult;

  EAF_ASSERT(data != NULL);
  EAF_ASSERT(len > 0U);

  EBF_CRITICAL_SECTION_ENTRY();
  written = fwrite(data, sizeof(uint8_t), (size_t)len, stdout);
  flushResult = fflush(stdout);
  EBF_CRITICAL_SECTION_EXIT();

  return ((written == (size_t)len) && (flushResult == 0));
}

void EBF_entryCriticalSection(void)
{
  // Detect nested critical sections.
  if (EBF_critSecNestCnt != 0)
  {
    EAF_ERROR_IN_CRITICAL_SECTION();
  }

  (void)pthread_mutex_lock(&EBF_critSecMutex);
  EBF_critSecNestCnt++;
}

void EBF_exitCriticalSection(void)
{
  // Detect nested critical sections and exits without entry.
  if (EBF_critSecNestCnt != 1)
  {
    EAF_ERROR();
  }

  EBF_critSecNestCnt--;
  (void)pthread_mutex_unlock(&EBF_critSecMutex);
}

bool EBF_isInCriticalSection(void)
{
  return (EBF_critSecNestCnt > 0);
}

void EBF_noOperation(void)
{
  __asm__ volatile("nop");
}
