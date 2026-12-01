#ifndef LAB4C_EVENTS_H
#define LAB4C_EVENTS_H
#include <stdio.h>
#include <stdlib.h>

/* Passive measurement only. No return value or state is read by prediction,
 * cache replacement, memory scheduling, or training. Sequence numbers merge
 * the two observer streams without changing simulator request identities.
 */
extern unsigned long long lab4c_event_sequence;
static inline void lab4c_event(const char* event, unsigned core, unsigned measured,
                               unsigned enabled, const void* request,
                               const void* other, unsigned long long addr,
                               unsigned long long victim, unsigned level,
                               unsigned detail) {
  if (!enabled || !measured) return;
  static FILE* out = NULL;
  if (!out) {
    out = fopen(LAB4C_TRACE_FILE, "w");
    if (!out) { perror(LAB4C_TRACE_FILE); exit(EXIT_FAILURE); }
    setvbuf(out, NULL, _IOFBF, 1024 * 1024);
    fprintf(out, "seq,event,core,request,other,addr,victim,level,detail\n");
  }
  fprintf(out, "%llu,%s,%u,%p,%p,0x%llx,0x%llx,%u,%u\n",
          ++lab4c_event_sequence, event, core, request, other, addr, victim, level, detail);
}
#define LAB4C_EVENT(event, core, request, other, addr, victim, level, detail) \
  lab4c_event(event, core, (warmup_dump_done && warmup_dump_done[core]), \
              PREF_FRAMEWORK_ON, request, other, addr, victim, level, detail)
#endif
