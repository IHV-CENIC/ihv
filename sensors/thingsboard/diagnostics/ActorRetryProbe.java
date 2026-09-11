import org.thingsboard.server.actors.*;
import org.thingsboard.server.common.msg.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

public class ActorRetryProbe {
  static void check(int limit, boolean expectedRecovery) throws Exception {
    var attempts = new AtomicInteger();
    var delivered = new CountDownLatch(1);
    var stopped = new CountDownLatch(1);
    var system = new DefaultTbActorSystem(new TbActorSystemSettings(5, 1, limit));
    var dispatcher = Executors.newSingleThreadExecutor();
    system.createDispatcher("probe", dispatcher);
    try {
      var actor = new AbstractTbActor() {
        public void init(TbActorCtx ctx) throws TbActorException {
          super.init(ctx);
          if (attempts.incrementAndGet() <= 11)
            throw new RuntimeException(new TimeoutException("temporary script dependency outage"));
        }
        public InitFailureStrategy onInitFailure(int attempt, Throwable failure) {
          return InitFailureStrategy.retryWithDelay(1);
        }
        public boolean process(TbActorMsg msg) { delivered.countDown(); return true; }
      };
      var ref = system.createRootActor("probe", new TbActorCreator() {
        public TbActorId createActorId() { return () -> null; }
        public TbActor createActor() { return actor; }
      });
      ref.tell(new TbActorMsg() {
        public MsgType getMsgType() { return MsgType.values()[0]; }
        public void onTbActorStopped(TbActorStopReason reason) { stopped.countDown(); }
      });
      boolean recovered = delivered.await(2, TimeUnit.SECONDS);
      System.out.printf("RESULT limit=%d attempts=%d recovered=%s stopped=%s%n", limit, attempts.get(), recovered, stopped.getCount() == 0);
      if (recovered != expectedRecovery || attempts.get() != (expectedRecovery ? 12 : 10))
        throw new AssertionError("unexpected actor recovery behavior");
      if (expectedRecovery && stopped.getCount() == 0) throw new AssertionError("queued message was discarded");
    } finally { dispatcher.submit(() -> {}).get(); system.stop(); }
  }
  public static void main(String[] args) throws Exception { check(10, false); check(0, true); }
}
