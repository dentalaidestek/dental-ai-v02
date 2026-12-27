// node test ortamında yerel modüller yüklenemediği için api.ts zincirinin
// test köstebeği (yalnızca fotoFikir* testleri tarafından bağlanır).
module.exports={
 getRandomBytesAsync:async n=>new Uint8Array(Number(n)||16),
 randomUUID:()=>'00000000-0000-4000-8000-000000000000',
 digestStringAsync:async()=>'0'.repeat(64),
};
