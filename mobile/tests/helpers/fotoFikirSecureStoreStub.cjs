// node test ortamında yerel modüller yüklenemediği için api.ts zincirinin
// test köstebeği (yalnızca fotoFikir* testleri tarafından bağlanır).
module.exports={getItemAsync:async()=>null,setItemAsync:async()=>{},deleteItemAsync:async()=>{}};
