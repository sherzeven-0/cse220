#ifndef LAB4_PROFILE_H
#define LAB4_PROFILE_H
#ifndef LAB4_PARTA_PROFILE_ENABLED
#define LAB4_PARTA_PROFILE_ENABLED 0
#endif
#include <stdio.h>
#include <stdlib.h>

/* Offline diagnostic output; no simulator state is changed.
 * DCACHE ids identify ops. MLC ids are diagnostic oldest-op snapshots,
 * and must not be used to join a request's loadPC to a dynamic load.
 * MLC addresses are request/cache-line addresses, not exact load VAs.
 */
static inline void lab4_log(const char* filename, const char* event,
                           unsigned int core, unsigned int measured,
                           unsigned long long id, unsigned long long pc,
                           unsigned long long addr) {
  if (!LAB4_PARTA_PROFILE_ENABLED) return;
  if (!measured) return;
  static FILE* out = NULL;
  if (!out) {
    out = fopen(filename, "w");
    if (!out) { perror(filename); exit(EXIT_FAILURE); }
    setvbuf(out, NULL, _IOFBF, 1024 * 1024);
    fprintf(out, "event,core,measured,id,pc,addr\n");
  }
  fprintf(out, "%s,%u,%u,%llu,0x%llx,0x%llx\n",
          event, core, measured, id, pc, addr);
}

/* Diagnostic dedup table; not prefetcher metadata or prediction state. */
static inline void lab4_signature(unsigned int core, unsigned long long pc,
                                 unsigned int size, unsigned long long low,
                                 unsigned long long high, const char* name) {
  if (!LAB4_PARTA_PROFILE_ENABLED) return;
  struct Entry {
    unsigned long long pc, low, high;
    unsigned int core, size, used;
  };
  static struct Entry seen[131072];
  static FILE* out = NULL;
  unsigned int slot = (unsigned int)((pc ^ (pc >> 13) ^ low) & 131071);
  for (unsigned int probe = 0; probe < 131072; ++probe) {
    struct Entry* e = &seen[slot];
    if (!e->used) {
      if (!out) {
        out = fopen("lab4_signatures.csv", "w");
        if (!out) { perror("lab4_signatures.csv"); exit(EXIT_FAILURE); }
        fprintf(out, "core,pc,size,opcode_lsb,opcode_msb,mnemonic\n");
      }
      e->used = 1; e->core = core; e->pc = pc; e->size = size;
      e->low = low; e->high = high;
      fprintf(out, "%u,0x%llx,%u,%016llx,%016llx,%.16s\n",
              core, pc, size, low, high, name);
      fflush(out);
      return;
    }
    if (e->core == core && e->pc == pc && e->size == size &&
        e->low == low && e->high == high) return;
    slot = (slot + 1) & 131071;
  }
  fprintf(stderr, "LAB4 signature diagnostic table full\n");
  exit(EXIT_FAILURE);
}


/* Trace ordering diagnostics. Do not deduplicate repeated keys silently. */
static inline void lab4_load_order(unsigned int core, unsigned long long uid,
                                  unsigned int uop, unsigned int load,
                                  unsigned long long old_id,
                                  unsigned long long op_num,
                                  unsigned long long pc,
                                  unsigned long long addr) {
  if (!LAB4_PARTA_PROFILE_ENABLED) return;
  static FILE* out = NULL;
  if (!out) {
    out = fopen("lab4_load_order.csv", "w");
    if (!out) { perror("lab4_load_order.csv"); exit(EXIT_FAILURE); }
    setvbuf(out, NULL, _IOFBF, 1024 * 1024);
    fprintf(out, "core,inst_uid,uop_seq,load_seq,old_id,op_num,pc,addr\n");
  }
  fprintf(out, "%u,%llu,%u,%u,%llu,%llu,0x%llx,0x%llx\n",
          core, uid, uop, load, old_id, op_num, pc, addr);
}

#endif
